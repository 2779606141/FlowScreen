using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
internal static partial class FlowArrows {
    const uint RawPrev=0x8054,RawNext=0x8055,RawReady=0x8056;
    [StructLayout(LayoutKind.Sequential)]
    struct Device { public ushort page,usage; public uint flags; public IntPtr hwnd; }
    [DllImport("user32.dll",SetLastError=true)] static extern bool RegisterRawInputDevices(ref Device dev,uint count,uint cb);
    [DllImport("user32.dll")] static extern uint GetRawInputData(IntPtr input,uint command,IntPtr data,ref uint cb,uint header);
    [DllImport("user32.dll")] static extern IntPtr DispatchMessageW(ref MSG m);
    static bool rawRight,rawLeft;
    static int held;
    static int[] lastHook={0,0};
    static void NoteHook(uint key){
        lastHook[key==LEFT?0:1]=Environment.TickCount;
    }
    static uint RouteRaw(uint key,int flags,bool extra,int tick) {
        bool ext=(flags&2)!=0, up=(flags&1)!=0;
        if(key==0x11||key==LCTRL||key==RCTRL){
            if(ext||key==RCTRL)rawRight=!up;
            else rawLeft=!up;
            return 0;
        }
        if((key!=LEFT&&key!=RIGHT)||!ext)return 0;
        int bit=key==LEFT?1:2;
        if(up){held&=~bit;consumed&=~bit;return 0;}
        if((held&bit)!=0)return 0;
        held|=bit;
        if(!rawRight||rawLeft||extra||(consumed&bit)!=0)return 0;
        int last=lastHook[key==LEFT?0:1];
        if(last!=0&&unchecked((uint)(tick-last))<55)return 0;
        return key==LEFT?RawPrev:RawNext;
    }
    sealed class Sink:NativeWindow,IDisposable {
        readonly IntPtr buf=Marshal.AllocHGlobal(64);
        public bool Start(){
            var cp=new CreateParams{Parent=new IntPtr(-3),Caption="Flow navigation"};
            CreateHandle(cp);
            var dev=new Device{page=1,usage=6,flags=0x100,hwnd=Handle};
            return RegisterRawInputDevices(ref dev,1,(uint)Marshal.SizeOf(typeof(Device)));
        }
        public void Dispose(){if(Handle!=IntPtr.Zero)DestroyHandle();Marshal.FreeHGlobal(buf);}
        protected override void WndProc(ref Message m){
            if(m.Msg==0xff){
                uint n=64;int off=8+2*IntPtr.Size;
                uint len=GetRawInputData(m.LParam,0x10000003,buf,ref n,(uint)off);
                if(len>=off+16 && len<=64 && Marshal.ReadInt32(buf)==1){
                    uint key=(ushort)Marshal.ReadInt16(buf,off+6);
                    if(key==0x11||key==LCTRL||key==RCTRL||key==LEFT||key==RIGHT){
                        int flags=Marshal.ReadInt16(buf,off+2);
                        bool extra=(key==LEFT||key==RIGHT)&&(Down(SHIFT)||Down(MENU)||Down(LWIN)||Down(RWIN)||Down(LCTRL));
                        uint action=RouteRaw(key,flags,extra,Environment.TickCount);
                        if(action!=0)PostThreadMessageW(thread,action,UIntPtr.Zero,IntPtr.Zero);
                    }
                }
            }
            base.WndProc(ref m);
        }
    }
    static int CheckRaw(){
        foreach(uint key in new uint[]{LEFT,RIGHT}){
            RouteRaw(0x11,0,false,100);
            if(RouteRaw(key,2,false,105)!=0)return 21;
            RouteRaw(key,3,false,108);RouteRaw(0x11,1,false,110);
            RouteRaw(0x11,2,false,120);
            if(RouteRaw(key,0,false,122)!=0)return 22;
            if(RouteRaw(key,2,false,123)!=(key==LEFT?RawPrev:RawNext))return 23;
            if(RouteRaw(key,2,false,178)!=0)return 24;
            RouteRaw(key,3,false,179);
            lastHook[key==LEFT?0:1]=191;
            if(RouteRaw(key,2,false,193)!=0)return 25;
            RouteRaw(key,3,false,194);
            if(RouteRaw(key,2,true,266)!=0)return 26;
            RouteRaw(key,3,false,267);RouteRaw(0x11,3,false,269);
            if(RouteRaw(key,2,false,302)!=0)return 27;
            RouteRaw(key,3,false,307);
        }
        using(var s=new Sink()){return s.Start()?0:30;}
    }
}
