// Windows inbox WinUSB, MS9132 display interfaces only. No driver installation or flash writes.
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.ComponentModel;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

sealed class PanelUsb : IDisposable {
    const string UsbId = @"USB\VID_345F&PID_9132&MI_0";
    [DllImport("cfgmgr32.dll", CharSet=CharSet.Unicode)]
    static extern int CM_Locate_DevNodeW(out uint node, string id, uint flags);
    [DllImport("cfgmgr32.dll")]
    static extern int CM_Get_Parent(out uint parent, uint node, uint flags);
    [DllImport("cfgmgr32.dll", CharSet=CharSet.Unicode)]
    static extern int CM_Get_Device_Interface_List_SizeW(out uint n, ref Guid g, string id, uint flags);
    [DllImport("cfgmgr32.dll", CharSet=CharSet.Unicode)]
    static extern int CM_Get_Device_Interface_ListW(ref Guid g, string id, [Out] char[] list, uint n, uint flags);

    sealed class Port : IDisposable {
        internal uint parent;
        internal string service, path;
        SafeFileHandle file;
        internal IntPtr usb;
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
        static extern SafeFileHandle CreateFileW(string path,int access,int share,IntPtr security,int open,int flags,IntPtr template);
        [DllImport("winusb.dll", SetLastError=true)]
        static extern bool WinUsb_Initialize(SafeFileHandle file,out IntPtr usb);
        [DllImport("winusb.dll")]
        static extern bool WinUsb_Free(IntPtr usb);
        [DllImport("winusb.dll",SetLastError=true)]
        static extern bool WinUsb_SetPipePolicy(IntPtr handle,byte pipe,uint policy,uint size,ref uint value);
        [DllImport("winusb.dll",SetLastError=true)]
        static extern bool WinUsb_QueryInterfaceSettings(IntPtr handle,byte alt,[Out] byte[] descriptor);
        [DllImport("winusb.dll",SetLastError=true)]
        static extern bool WinUsb_QueryPipe(IntPtr handle,byte alt,byte index,[Out] byte[] info);

        internal static Port Find(int number) {
            Port match=null;
            string key=UsbId+number;
            using(var root=Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Enum\"+key)) {
                if(root==null)throw new IOException("No MS9132 interface "+number);
                foreach(string instance in root.GetSubKeyNames()) {
                    string id=key+@"\"+instance;
                    uint node;
                    if(CM_Locate_DevNodeW(out node,id,0)!=0)continue;
                    if(match!=null)throw new InvalidDataException("Ambiguous MS9132 interfaces");
                    match=new Port();
                    if(CM_Get_Parent(out match.parent,node,0)!=0)throw new IOException("No USB parent");
                    using(var reg=root.OpenSubKey(instance)) {
                        match.service=Convert.ToString(reg.GetValue("Service")).ToLowerInvariant();
                        if(match.service!="winusb")continue;
                        using(var props=reg.OpenSubKey("Device Parameters")) {
                            if(props==null)continue;
                            var ids=props.GetValue("DeviceInterfaceGUIDs") as string[] ??
                                new[]{Convert.ToString(props.GetValue("DeviceInterfaceGUID"))};
                            foreach(string guid in ids) {
                                uint count;
                                Guid g;
                                if(!Guid.TryParse(guid,out g)||CM_Get_Device_Interface_List_SizeW(out count,ref g,id,0)!=0||count<2||count>65536)continue;
                                char[] paths=new char[count];
                                if(CM_Get_Device_Interface_ListW(ref g,id,paths,count,0)==0) {
                                    string first=new string(paths).Split('\0')[0];
                                    if(first.Length>0) {match.path=first;break;}
                                }
                            }
                        }
                    }
                }
            }
            if(match==null)throw new IOException("MS9132 not present");
            return match;
        }
        internal void Open(byte number) {
            if(path==null)throw new IOException("WinUSB interface GUID unavailable");
            file=CreateFileW(path,unchecked((int)0xc0000000),0,IntPtr.Zero,3,0x40000000,IntPtr.Zero);
            if(file.IsInvalid||!WinUsb_Initialize(file,out usb))throw new Win32Exception();
            byte[] descriptor=new byte[9];
            if(!WinUsb_QueryInterfaceSettings(usb,0,descriptor)||descriptor[2]!=number)throw new InvalidDataException("Unexpected interface");
            if(number==3) {
                byte[] info=new byte[16];
                bool bulk=false;
                for(byte i=0;i<descriptor[4];i++)
                    if(WinUsb_QueryPipe(usb,0,i,info)&&BitConverter.ToInt32(info,0)==2&&info[4]==4)bulk=true;
                if(!bulk)throw new InvalidDataException("Missing video endpoint");
            }
            uint timeout=1200;
            if(!WinUsb_SetPipePolicy(usb,(byte)(number==3?4:0),3,4,ref timeout))throw new Win32Exception();
        }
        public void Dispose() {
            if(usb!=IntPtr.Zero){WinUsb_Free(usb);usb=IntPtr.Zero;}
            if(file!=null)file.Dispose();
        }
    }
    [StructLayout(LayoutKind.Sequential, Pack=1)]
    struct Setup { public byte type,request; public ushort value,index,length; }
    [DllImport("winusb.dll", SetLastError=true)]
    static extern bool WinUsb_ControlTransfer(IntPtr usb,Setup packet,[In,Out] byte[] data,uint size,out uint actual,IntPtr asyncPtr);
    [DllImport("winusb.dll", SetLastError=true)]
    static extern bool WinUsb_WritePipe(IntPtr usb,byte pipe,IntPtr data,uint size,out uint actual,IntPtr asyncPtr);
    readonly Port control=Port.Find(0), video=Port.Find(3);
    internal bool Native {
        get {
            if(control.parent!=video.parent)throw new InvalidDataException("Interfaces belong to different devices");
            if(control.service=="winusb"&&video.service=="winusb")return true;
            if(control.service=="hidusb"&&video.service=="libusb0")return false;
            throw new InvalidDataException("Mixed or unsupported driver pair");
        }
    }
    void Transfer(byte[] report,bool read) {
        var packet=new Setup{type=(byte)(read?0xa1:0x21),request=(byte)(read?1:9),value=0x300,length=8};
        uint actual;
        if(!WinUsb_ControlTransfer(control.usb,packet,report,8,out actual,IntPtr.Zero))throw new Win32Exception();
        if(actual!=8)throw new IOException("Short control report");
    }
    byte[] Command(params byte[] bytes) {
        Array.Resize(ref bytes,8);
        Transfer(bytes,false);
        if(bytes[0]==0xb5||bytes[0]==0xf5)Transfer(bytes,true);
        return bytes;
    }
    string Identity() {
        byte[] data=new byte[32];
        for(int i=0;i<32;i+=8) {
            Array.Copy(Command(0xf5,0,0x1f,(byte)(224+i)),0,data,i,8);
            Thread.Sleep(4);
        }
        if(data[0]!=90||data[1]!=165||data[2]!=26)throw new InvalidDataException("No MSDisplay identity");
        int end=3;
        while(end<32 && data[end]>=33 && data[end]<=126)end++;
        return Encoding.ASCII.GetString(data,3,end-3);
    }
    internal sealed class Profile {
        internal readonly string model;
        internal readonly int width,height,rotation;
        internal readonly byte mode;
        internal Profile(string name,int w,int h,int turn,byte timing){
            model=name;width=w;height=h;rotation=turn;mode=timing;
        }
        public override string ToString(){return model+" "+width+"x"+height+" "+rotation+"deg VIC"+mode;}
    }
    internal static Profile Identify(string serial) {
        var m=Regex.Match(serial,@"^([A-Z0-9]{7})([0-9]{4})\*([0-9]{4})");
        if(!m.Success)throw new InvalidDataException("Unrecognized MSDisplay model/geometry");
        string family=m.Groups[1].Value;
        int w=int.Parse(m.Groups[2].Value), h=int.Parse(m.Groups[3].Value);
        if(family=="VMAXB05"&&w==480&&h==480)return new Profile("TX-360",w,h,90,143);
        if(family=="MCVKC03"&&w==360&&h==960)return new Profile("VK03",w,h,0,160);
        if(family=="MCVKA12"&&w==480&&h==480)return new Profile("B360-GT",w,h,0,143);
        throw new InvalidDataException("Unlisted MSDisplay model or mismatched size");
    }
    internal Profile panel;
    internal void Probe() {
        if(!Native)throw new IOException("Not WinUSB");
        control.Open(0);
        video.Open(3);
        string id=Identity();
        panel=Identify(id);
    }

    // The mode is volatile. Only use it for a matching panel signature, never a generic adapter.
    void ReadRegister(int address) {
        Command(0xb5,(byte)(address>>8),(byte)address);
        Thread.Sleep(address==0x32?110:4);
    }
    void SetRegister(int address,byte value) {
        Command(0xb6,(byte)(address>>8),(byte)address,value);
        Thread.Sleep(4);
    }
    void Control(byte op,byte value,int delay,int check) {
        Command(0xa6,op,value);
        Thread.Sleep(delay);
        ReadRegister(check);
    }
    readonly object gate=new object();
    Timer timer;
    Exception fault;
    bool active;
    byte[] packet;
    internal void Start() {
        if(panel==null)throw new InvalidOperationException();
        Control(3,3,16,0xc558);
        SetRegister(0xdeee,1);
        Command(0xa6,7,1,2);
        Thread.Sleep(110);
        ReadRegister(0xc454);
        Control(5,0,16,0xc555);
        ReadRegister(0xf004);
        SetRegister(0xf004,0x6d);
        foreach(int reg in new[]{0xc424,0xc650,0xc30f,0xff00,0xf000,0x31,0x30,0x32,0x32})ReadRegister(reg);
        for(int i=0;i<128;i+=4)ReadRegister(0xc000+i);
        if(Identify(Identity()).ToString()!=panel.ToString())throw new IOException("Panel identity changed");
        ReadRegister(0x32);
        Control(5,0,16,0xc555);
        ReadRegister(0xf507);
        SetRegister(0xf507,2);
        Control(4,0,4,0xc555);
        ReadRegister(0x32);
        Control(3,3,16,0xc558);
        byte x=(byte)(panel.width>>8),w=(byte)panel.width,y=(byte)(panel.height>>8),h=(byte)panel.height;
        Command(0xa6,1,x,w,y,h,0x22,0);
        Thread.Sleep(16);
        ReadRegister(0xc555);
        Command(0xa6,2,panel.mode,0,x,w,y,h);
        Thread.Sleep(26);
        ReadRegister(0xc557);
        Control(4,1,4,0xc555);
        SetRegister(0xf24e,0);
        ReadRegister(0x32);
        ReadRegister(0xf242);
        packet=Envelope(panel.width,panel.height);
        timer=new Timer(Poll,null,130,130);
    }
    void Poll(object unused) {
        if(!Monitor.TryEnter(gate))return;
        try{if(timer!=null && fault==null)Command(0xb5,0,0x32);}
        catch(Exception e){fault=e;}
        finally{Monitor.Exit(gate);}
    }
    internal static byte[] Envelope(int w,int h) {
        int tail=8+2*w*h;
        byte[] b=new byte[tail+8];
        b[0]=b[tail]=255;
        b[tail+1]=192;
        b[5]=(byte)(w>>4);
        b[6]=(byte)((w<<4)|(h>>8));
        b[7]=(byte)h;
        return b;
    }
    // BGRX -> BT.601 limited-range 4:2:2. Share chroma between adjacent output pixels.
    static int Luma(int b,int g,int r){return (4096+66*r+129*g+25*b+128)>>8;}
    internal static void Encode(byte[] pixels,Profile p,byte[] target) {
        int w=p.width,h=p.height;
        if(pixels.Length!=w*h*4 || target.Length!=16+w*h*2 || w%2!=0)throw new ArgumentException("Frame geometry");
        int delta=p.rotation==90?-4*h:4;
        int to=8;
        for(int y=0;y<h;y++) {
            int a=p.rotation==90?4*((w-1)*h+y):4*y*w;
            for(int x=0;x<w;x+=2,a+=delta*2) {
                int b=a+delta;
                int red=pixels[a+2]+pixels[b+2],green=pixels[a+1]+pixels[b+1],blue=pixels[a]+pixels[b];
                target[to++]=(byte)((65792+112*blue-74*green-38*red)>>9);
                target[to++]=(byte)Luma(pixels[a],pixels[a+1],pixels[a+2]);
                target[to++]=(byte)((65792+112*red-94*green-18*blue)>>9);
                target[to++]=(byte)Luma(pixels[b],pixels[b+1],pixels[b+2]);
            }
        }
    }
    internal unsafe void Send(byte[] pixels) {
        Encode(pixels,panel,packet);
        lock(gate) {
            if(fault!=null)throw new IOException("Lost MS9132 control",fault);
            fixed(byte* head=packet){
                int offset=0;
                for(;;) {
                    uint actual,amount=(uint)Math.Min(65536,packet.Length-offset);
                    if(!WinUsb_WritePipe(video.usb,4,(IntPtr)(head+offset),amount,out actual,IntPtr.Zero))
                        throw new Win32Exception();
                    if(actual!=amount)throw new IOException("Partial video transfer");
                    if(amount==0)break;
                    offset+=(int)amount;
                }
            }
            if(!active) {
                Command(0xb5,0xf5,7);
                Command(0xb6,0xf5,7,0);
                Command(0xa6,5,1);
                Command(0xb5,0xc5,0x55);
                active=true;
            }
        }
    }
    public void Dispose(){
        lock(gate){
            if(timer!=null){timer.Dispose();timer=null;}
            video.Dispose();
            control.Dispose();
        }
    }
}
