using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO.MemoryMappedFiles;
using System.Runtime;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.ServiceProcess;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using LibreHardwareMonitor.Hardware;

// Only the service can publish. Clients may signal demand, never send commands.
sealed class SensorService : ServiceBase {
    const string NameKey = @"Global\FlowScreen.Metrics.v1";
    const int Capacity = 1024 * 1024;
    readonly ManualResetEvent stop = new ManualResetEvent(false);
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    Thread worker;
    int sequence;
    static void Main() { Run(new SensorService { ServiceName="FlowScreenSensors", CanShutdown=true }); }
    protected override void OnStart(string[] args) {
        worker = new Thread(Reader) { IsBackground = true };
        worker.Start();
    }
    protected override void OnShutdown() { OnStop(); }
    protected override void OnStop() { stop.Set(); worker.Join(8000); }

    sealed class Demand : IDisposable {
        readonly EventWaitHandle signal;
        long until;
        internal Demand(string suffix, EventWaitHandleSecurity acl) {
            bool created;
            signal=new EventWaitHandle(false,EventResetMode.AutoReset,NameKey+"."+suffix,out created,acl);
        }
        internal bool Active(long now) {
            if (signal.WaitOne(0)) until=now+6000;
            return now<until;
        }
        public void Dispose() { signal.Dispose(); }
    }
    static void Collect(IHardware device, List<object> rows, bool full) {
        try {
            device.Update();
            string group=device.HardwareType.ToString();
            string category=group.StartsWith("Gpu",StringComparison.Ordinal) ? "Gpu" :
                (group=="SuperIO" || group=="Motherboard" || group=="Cooler") ? "Cooling" : group;
            foreach (ISensor s in device.Sensors) {
                string kind=s.SensorType.ToString();
                if (!full && !SensorRules.Keep.Contains(category+"/"+kind+"/"+s.Name)) continue;
                float? v = s.Value;
                if (v.HasValue && (float.IsInfinity(v.Value) || float.IsNaN(v.Value))) v = null;
                rows.Add(new { id=s.Identifier.ToString(), device=device.Name,
                    group, name=s.Name, kind, value=v });
            }
        } catch (Exception) { /* A disconnected device must not stop other sources. */ }
        foreach (IHardware child in device.SubHardware) Collect(child, rows, full);
    }
    void Publish(MemoryMappedViewAccessor view, List<object> data) {
        byte[] bytes = Encoding.UTF8.GetBytes(json.Serialize(data));
        if (bytes.Length > Capacity - 16) return;
        view.Write(0, ++sequence);
        Thread.MemoryBarrier();
        view.WriteArray(16, bytes, 0, bytes.Length);
        view.Write(4, bytes.Length);
        view.Write(8, DateTime.UtcNow.ToFileTimeUtc());
        Thread.MemoryBarrier();
        view.Write(0, ++sequence);
    }
    // Work only on our own process. Device discovery loads code and buffers
    // that aren't touched by subsequent samples. Trim after a phase change,
    // never on a polling timer. A failed trim must not interrupt telemetry.
    [DllImport("kernel32.dll", ExactSpelling=true)]
    static extern bool SetProcessWorkingSetSize(IntPtr process, IntPtr min, IntPtr max);
    [DllImport("kernel32.dll", ExactSpelling=true)]
    static extern IntPtr GetCurrentProcess();

    sealed class Residency {
        const int MinTrimIntervalMs = 15000;
        const int NurseryBudget = 1024 * 1024;
        long nextTrim, heapAfterCollection;
        bool pending;
        internal void AfterSample(long now, bool released) {
            pending |= released;
            try {
                if (pending && now >= nextTrim) {
                    pending = false;
                    nextTrim = now + MinTrimIntervalMs;
                    GCSettings.LargeObjectHeapCompactionMode = GCLargeObjectHeapCompactionMode.CompactOnce;
                    GC.Collect(GC.MaxGeneration, GCCollectionMode.Forced, true, true);
                    heapAfterCollection = GC.GetTotalMemory(false);
                    IntPtr trim = new IntPtr(-1);
                    SetProcessWorkingSetSize(GetCurrentProcess(), trim, trim);
                    return;
                }
                // Cap short-lived rows and JSON allocations without forcing
                // collection for every sample or waiting on finalizers.
                long heap = GC.GetTotalMemory(false);
                if (heap < heapAfterCollection) heapAfterCollection = heap;
                if (heap - heapAfterCollection >= NurseryBudget) {
                    GC.Collect(0, GCCollectionMode.Forced, true);
                    heapAfterCollection = GC.GetTotalMemory(false);
                }
            } catch (Exception) { /* Optional memory maintenance only. */ }
        }
    }

    void Sample(Computer pc, MemoryMappedViewAccessor view, bool full) {
        var rows = new List<object>();
        foreach (IHardware hardware in pc.Hardware) Collect(hardware, rows,full);
        Publish(view, rows);
    }

    void Reader() {
        var system = new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null);
        var local = new SecurityIdentifier(WellKnownSidType.InteractiveSid, null);
        var acl = new MemoryMappedFileSecurity();
        acl.AddAccessRule(new AccessRule<MemoryMappedFileRights>(system, MemoryMappedFileRights.FullControl, AccessControlType.Allow));
        acl.AddAccessRule(new AccessRule<MemoryMappedFileRights>(local, MemoryMappedFileRights.Read, AccessControlType.Allow));
        var eventAcl = new EventWaitHandleSecurity();
        eventAcl.AddAccessRule(new EventWaitHandleAccessRule(system, EventWaitHandleRights.FullControl, AccessControlType.Allow));
        eventAcl.AddAccessRule(new EventWaitHandleAccessRule(local, EventWaitHandleRights.Modify, AccessControlType.Allow));
        bool created;
        using (var map = MemoryMappedFile.CreateNew(NameKey, Capacity, MemoryMappedFileAccess.ReadWrite,
            MemoryMappedFileOptions.None, acl, System.IO.HandleInheritability.None))
        using (var view = map.CreateViewAccessor())
        using (var picker=new Demand("Picker",eventAcl))
        using (var legacy=new Demand("Legacy",eventAcl))
        using (var network=new Demand("Network",eventAcl))
        using (var storage=new Demand("Storage",eventAcl))
        using (var memory=new Demand("Memory",eventAcl))
        using (var cooling=new Demand("Cooling",eventAcl))
        using (var request = new EventWaitHandle(false, EventResetMode.AutoReset, NameKey+".Read", out created, eventAcl)) {
            var clock=Stopwatch.StartNew();
            var residency=new Residency();
            var signals = new WaitHandle[]{stop, request};
            while (WaitHandle.WaitAny(signals) == 1) {
                var pc = new Computer { IsCpuEnabled=true, IsGpuEnabled=true };
                try {
                    pc.Open();
                    bool first=true, expanded=false;
                    do {
                        long now=clock.ElapsedMilliseconds;
                        bool full=legacy.Active(now);
                        bool all=picker.Active(now) || full;
                        // Renew leases independently. Merely showing a network
                        // widget must not keep the disk or motherboard open.
                        try { pc.IsNetworkEnabled=network.Active(now) || all; } catch(Exception) {}
                        try { pc.IsStorageEnabled=storage.Active(now) || all; } catch(Exception) {}
                        try { pc.IsMemoryEnabled=memory.Active(now) || all; } catch(Exception) {}
                        try { pc.IsMotherboardEnabled=cooling.Active(now) || all; } catch(Exception) {}
                        try { pc.IsBatteryEnabled=full; } catch(Exception) {}
                        Sample(pc, view, full);
                        // Picker and compatibility requests expire after six
                        // seconds. Keep the groups used by visible widgets.
                        residency.AfterSample(clock.ElapsedMilliseconds, first || (expanded && !all));
                        first=false;
                        expanded=all;
                        if (stop.WaitOne(1000)) return;
                    } while (WaitHandle.WaitAny(signals, 15000) == 1);
                } catch (Exception) {
                    if (stop.WaitOne(5000)) return;
                } finally {
                    try { pc.Close(); } catch (Exception) {}
                    if (!stop.WaitOne(0)) residency.AfterSample(clock.ElapsedMilliseconds, true);
                }
            }
        }
    }
}
