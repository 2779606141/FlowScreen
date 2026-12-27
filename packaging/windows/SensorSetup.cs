using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Principal;
using System.Security.AccessControl;
using System.ServiceProcess;
using System.Windows.Forms;
using Microsoft.Win32;

static class SensorSetup {
    const string Service = "FlowScreenSensors";
    static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "FlowScreen Sensors");
    static readonly string Binary = Path.Combine(Folder, "FlowScreenSensors.exe");
    static void Control(string args) {
        var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"sc.exe"),args) {
            UseShellExecute=false, CreateNoWindow=true
        };
        using (var p=Process.Start(info)) {
            p.WaitForExit();
            if (p.ExitCode!=0) throw new Exception("服务管理错误 " + p.ExitCode);
        }
    }
    static void CheckFolder() {
        if ((File.GetAttributes(Folder) & FileAttributes.ReparsePoint)!=0)
            throw new Exception("请检查服务目录。");
        var owner=(SecurityIdentifier)Directory.GetAccessControl(Folder).GetOwner(typeof(SecurityIdentifier));
        if (!owner.IsWellKnown(WellKnownSidType.BuiltinAdministratorsSid) && !owner.IsWellKnown(WellKnownSidType.LocalSystemSid))
            throw new Exception("服务目录所有者异常。");
    }
    static void Apply(bool remove) {
        var asm = Assembly.GetExecutingAssembly();
        string path = Registry.GetValue(@"HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\"+Service,"ImagePath",null) as string;
        if (Directory.Exists(Folder)) CheckFolder();
        if (path!=null) {
            if (!String.Equals(path,"\""+Binary+"\"",StringComparison.OrdinalIgnoreCase))
                throw new Exception("存在其他同名服务。");
            using (var s=new ServiceController(Service)) {
                if (s.Status!=ServiceControllerStatus.Stopped) {
                    s.Stop();
                    s.WaitForStatus(ServiceControllerStatus.Stopped,TimeSpan.FromSeconds(20));
                }
            }
            if (remove) Control("delete "+Service);
        }
        if (!Directory.Exists(Folder) && remove) return;
        var acl = new DirectorySecurity();
        acl.SetAccessRuleProtection(true,false);
        var admins=new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid,null);
        foreach (var sid in new [] {admins, new SecurityIdentifier(WellKnownSidType.LocalSystemSid,null),
                                   new SecurityIdentifier(WellKnownSidType.BuiltinUsersSid,null)}) {
            acl.AddAccessRule(new FileSystemAccessRule(sid, sid.IsWellKnown(WellKnownSidType.BuiltinUsersSid)
                ? FileSystemRights.ReadAndExecute : FileSystemRights.FullControl,
                InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit, PropagationFlags.None, AccessControlType.Allow));
        }
        if (!Directory.Exists(Folder)) {
            acl.SetOwner(admins);
            Directory.CreateDirectory(Folder, acl);
        } else Directory.SetAccessControl(Folder, acl);
        CheckFolder();
        foreach (string name in asm.GetManifestResourceNames()) {
            if (Path.GetFileName(name)!=name) throw new InvalidDataException();
            string dest=Path.Combine(Folder,name);
            File.Delete(dest);
            if (remove) continue;
            using (var src=asm.GetManifestResourceStream(name))
            using (var file=new FileStream(dest,FileMode.CreateNew,FileAccess.Write)) src.CopyTo(file);
        }
        if (remove) {
            if (Directory.GetFileSystemEntries(Folder).Length==0) Directory.Delete(Folder);
            return;
        }
        if (path==null) Control("create "+Service+" binPath= \"\\\""+Binary+"\\\"\" start= auto DisplayName= \"FlowScreen Sensors\"");
        using (var s=new ServiceController(Service)) {
            s.Start();
            s.WaitForStatus(ServiceControllerStatus.Running, TimeSpan.FromSeconds(20));
        }
    }
    [STAThread]
    static int Main(string[] args) {
        try {
            string mode=args.Length==1 ? args[0] : "install";
            if (mode!="install" && mode!="remove") return 2;
            if (!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator)) {
                using (var p=Process.Start(new ProcessStartInfo(Application.ExecutablePath,mode) {Verb="runas", UseShellExecute=true})) {
                    p.WaitForExit();
                    return p.ExitCode;
                }
            }
            Apply(mode=="remove");
            return 0;
        } catch (Exception e) {
            MessageBox.Show(e.Message,"FlowScreen · 硬件传感器");
            return 1;
        }
    }
}
