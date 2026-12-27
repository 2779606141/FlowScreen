using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

// If an external display controller owns PanelDark, its DDC/HID policy is authoritative.
// Otherwise use Windows' monitor power events to pause the renderer on screen-off.
internal sealed class PanelPower : NativeWindow {
    [DllImport("user32.dll", SetLastError=true)]
    static extern IntPtr RegisterPowerSettingNotification(IntPtr recipient, ref Guid key, int flags);
    [DllImport("user32.dll")]
    static extern bool UnregisterPowerSettingNotification(IntPtr registration);
    static readonly Guid Display=new Guid("6fe69556-704a-47a0-8f24-c28d936fda47");
    static volatile bool off;
    static int listening;
    public static void Start(){
        if(Interlocked.Exchange(ref listening,1)!=0)return;
        Thread listener=new Thread(new ThreadStart(delegate(){
            try{
                var window=new PanelPower();
                window.CreateHandle(new CreateParams());
                var key=Display;
                var registration=RegisterPowerSettingNotification(window.Handle,ref key,0);
                try{if(registration!=IntPtr.Zero)Application.Run();}
                finally{
                    if(registration!=IntPtr.Zero)UnregisterPowerSettingNotification(registration);
                    window.DestroyHandle();
                }
            }catch{off=false;}
        }));
        listener.IsBackground=true;
        listener.Start();
    }
    protected override void WndProc(ref Message m){
        if(m.Msg==0x218 && m.WParam.ToInt64()==0x8013 && m.LParam!=IntPtr.Zero){
            Guid key=(Guid)Marshal.PtrToStructure(m.LParam,typeof(Guid));
            if(key==Display && Marshal.ReadInt32(m.LParam,16)>=4)
                off=Marshal.ReadInt32(m.LParam,20)==0;
        }
        base.WndProc(ref m);
    }
    public static bool Dark(){
        EventWaitHandle external;
        try{
            if(EventWaitHandle.TryOpenExisting(@"Local\Flow480.PanelDark.v1",out external))
                using(external)return external.WaitOne(0);
        }catch(UnauthorizedAccessException){}
        return off;
    }
}
