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
    static int Main(string[] args){
        if(args.Length==1&&args[0]=="--check")return Check();
        uint pid;
        if(args.Length!=2||!uint.TryParse(args[0],out pid)||!uint.TryParse(args[1],out thread))return 2;
        IntPtr owner=OpenProcess(0x100000,false,pid);
        if(owner==IntPtr.Zero)return 3;
        IntPtr h=SetWindowsHookExW(13,callback,GetModuleHandleW(IntPtr.Zero),0);
        if(h==IntPtr.Zero){CloseHandle(owner);return 4;}
        try{
            using(var sink=new Sink()){try{if(sink.Start())PostThreadMessageW(thread,RawReady,UIntPtr.Zero,IntPtr.Zero);}catch{} if(!PostThreadMessageW(thread,0x8053,UIntPtr.Zero,IntPtr.Zero))return 5;
            MSG m;
            while(MsgWaitForMultipleObjects(1,ref owner,false,0xffffffff,0x04ff)==1){
                while(PeekMessageW(out m,IntPtr.Zero,0,0,1)){if(m.message==0x12)return 0; DispatchMessageW(ref m);}
            }
        }}finally{
            UnhookWindowsHookEx(h);
            CloseHandle(owner);
        }
        return 0;
    }
}
