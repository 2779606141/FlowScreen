using System;
using System.Runtime.InteropServices;

// Side-specific FlowAI navigation only. Never save or forward typed text.
internal static partial class FlowArrows {
    const uint LEFT=0x25, RIGHT=0x27, Prev=0x8051, Next=0x8052;
    const int EXTENDED=1, UP=0x80, INJECTED=0x10, ALT=0x20;
    const int RCTRL=0xa3, LCTRL=0xa2, SHIFT=0x10, MENU=0x12, LWIN=0x5b, RWIN=0x5c;
    delegate IntPtr Callback(int code, IntPtr w, IntPtr data);
    static readonly Callback callback=OnKey;
    static uint thread;
    static int consumed=0;
    [StructLayout(LayoutKind.Sequential)]
    struct MSG {public IntPtr hwnd;public uint message;public UIntPtr w;public IntPtr l;public uint time;public int x,y;public uint reserved;}
    [DllImport("user32.dll",SetLastError=true)] static extern IntPtr SetWindowsHookExW(int type,Callback fn,IntPtr mod,uint tid);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr h,int code,IntPtr w,IntPtr data);
    [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr hook);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern bool PostThreadMessageW(uint tid,uint id,UIntPtr wp,IntPtr lp);
    [DllImport("user32.dll")] static extern bool PeekMessageW(out MSG m,IntPtr hwnd,uint min,uint max,uint remove);
    [DllImport("user32.dll")] static extern uint MsgWaitForMultipleObjects(uint count,ref IntPtr handle,bool all,uint ms,uint mask);
    [DllImport("kernel32.dll")] static extern IntPtr GetModuleHandleW(IntPtr name);
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint a,bool inherit,uint pid);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    static bool Down(int v){return GetAsyncKeyState(v)<0;}
    // 0 passes to Windows, 1 suppresses the paired up/repeat, other values request a page.
    static uint Route(uint key,int flags,bool right,bool left,bool extra){
        if((key!=LEFT&&key!=RIGHT)||(flags&(EXTENDED|INJECTED))!=EXTENDED)return 0;
        int bit=key==LEFT?1:2;
        if((flags&UP)!=0){
            if((consumed&bit)==0)return 0;
            consumed&=~bit;
            return 1;
        }
        if((consumed&bit)!=0)return 1;
        if(!right||left||extra||(flags&ALT)!=0)return 0;
        consumed|=bit;
        return key==LEFT?Prev:Next;
    }
    static IntPtr OnKey(int code,IntPtr w,IntPtr data){
        if(code==0){
            uint key=(uint)Marshal.ReadInt32(data);
            if(key==LEFT||key==RIGHT){
                int flags=Marshal.ReadInt32(data,8);
                uint action=Route(key,flags,Down(RCTRL),Down(LCTRL),Down(SHIFT)||Down(MENU)||Down(LWIN)||Down(RWIN));
                if(action==1){if((flags&UP)!=0)held&=~(key==LEFT?1:2);return new IntPtr(1);}
                if(action>1){
                    if(PostThreadMessageW(thread,action,UIntPtr.Zero,IntPtr.Zero)){NoteHook(key);return new IntPtr(1);}
                    consumed&=~(key==LEFT?1:2);
                }
            }
        }
        return CallNextHookEx(IntPtr.Zero,code,w,data);
    }
    static int Check(){
        foreach(uint key in new uint[]{LEFT,RIGHT}){
            for(int mods=0;mods<8;mods++){
                bool r=(mods&1)!=0,l=(mods&2)!=0,x=(mods&4)!=0;
                bool exact=r&&!l&&!x;
                if(Route(key,0,r,l,x)!=0||Route(key,EXTENDED|INJECTED,r,l,x)!=0)return 11;
                if(Route(key,EXTENDED,r,l,x)!=(exact?(key==LEFT?Prev:Next):0))return 12;
                if(Route(key,EXTENDED,r,l,x)!=(exact?1u:0u))return 13;
                if(Route(key,EXTENDED|UP,false,false,false)!=(exact?1u:0u))return 14;
                if(consumed!=0)return 15;
            }
        }
        return CheckRaw();
    }
    // Same-session user controller announces its message queue. Exchange only two IDs.
    const string Channel=@"Local\Flow480.NavOwner.1";
    const uint Alive=0x8057;
    [DllImport("kernel32.dll")] static extern IntPtr OpenThread(uint access,bool inherit,uint threadId);
    [DllImport("kernel32.dll")] static extern uint GetProcessIdOfThread(IntPtr h);
    static bool GetController(out uint pid,out uint tid){
        pid=tid=0;
        try{
            using(var map=System.IO.MemoryMappedFiles.MemoryMappedFile.OpenExisting(Channel,System.IO.MemoryMappedFiles.MemoryMappedFileRights.Read))
            using(var v=map.CreateViewAccessor(0,8,System.IO.MemoryMappedFiles.MemoryMappedFileAccess.Read)){
                pid=v.ReadUInt32(0);tid=v.ReadUInt32(4);
                return pid!=0 && tid!=0;
            }
        }catch(System.IO.IOException){return false;}
         catch(UnauthorizedAccessException){return false;}
    }
    static bool Verify(uint pid,uint tid){
        IntPtr th=OpenThread(0x800,false,tid);
        if(th==IntPtr.Zero)return false;
        try{if(GetProcessIdOfThread(th)!=pid)return false;}finally{CloseHandle(th);}
        try{
            using(var target=System.Diagnostics.Process.GetProcessById((int)pid))
            using(var self=System.Diagnostics.Process.GetCurrentProcess()){
                return target.SessionId==self.SessionId &&
                    string.Equals(target.ProcessName,"pythonw",StringComparison.OrdinalIgnoreCase);
            }
        }catch(Exception){return false;}
    }
    static void Listen(uint pid){
        IntPtr owner=OpenProcess(0x100000,false,pid);
        if(owner==IntPtr.Zero)return;
        consumed=held=0;rawLeft=rawRight=false;lastHook[0]=lastHook[1]=0;
        var h=SetWindowsHookExW(13,callback,GetModuleHandleW(IntPtr.Zero),0);
        if(h==IntPtr.Zero){CloseHandle(owner);return;}
        try{
            using(var sink=new Sink()){
                try{if(sink.Start())PostThreadMessageW(thread,RawReady,UIntPtr.Zero,IntPtr.Zero);}catch{}
                if(!PostThreadMessageW(thread,0x8053,UIntPtr.Zero,IntPtr.Zero))return;
                var timer=System.Diagnostics.Stopwatch.StartNew();
                long next=0;
                while(true){
                    if(timer.ElapsedMilliseconds>=next){
                        uint p,t;
                        if(!GetController(out p,out t)||p!=pid||t!=thread)return;
                        if(!PostThreadMessageW(thread,Alive,UIntPtr.Zero,IntPtr.Zero))return;
                        next=timer.ElapsedMilliseconds+2000;
                    }
                    uint result=MsgWaitForMultipleObjects(1,ref owner,false,1000,0x04ff);
                    if(result==258)continue;
                    if(result!=1)return;
                    MSG m;
                    while(PeekMessageW(out m,IntPtr.Zero,0,0,1)){
                        if(m.message==0x12)return;
                        DispatchMessageW(ref m);
                    }
                }
            }
        }finally{UnhookWindowsHookEx(h);CloseHandle(owner);}
    }
    static int Main(string[] args){
        if(args.Length==1&&args[0]=="--check")return Check();
        if(args.Length!=0)return 2;
        using(var id=System.Security.Principal.WindowsIdentity.GetCurrent()){
            if(!new System.Security.Principal.WindowsPrincipal(id).IsInRole(System.Security.Principal.WindowsBuiltInRole.Administrator))return 6;
        }
        bool first;
        using(var guard=new System.Threading.Mutex(true,@"Local\Flow480.NavAdmin.1",out first)){
            if(!first)return 0;
            while(true){
                uint pid;
                if(GetController(out pid,out thread)&&Verify(pid,thread))Listen(pid);
                System.Threading.Thread.Sleep(1000);
            }
        }
    }
}