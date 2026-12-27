using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;

// WASAPI shared render endpoint, never a microphone. Keep only the last FFT window.
static class Loopback {
    [ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDevices {}
    [ComImport,Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Devices {
        void EnumAudioEndpoints(int flow,int mask,out IntPtr result);
        void GetDefaultAudioEndpoint(int flow,int role,out Device result);
    }
    [ComImport,Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Device {
        void Activate(ref Guid iid,int context,IntPtr p,[MarshalAs(UnmanagedType.IUnknown)]out object obj);
        void OpenPropertyStore(int mode,out IntPtr v);
        void GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
    }
    [ComImport,Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Client {
        void Initialize(int mode,uint flags,long duration,long period,IntPtr format,IntPtr session);
        void GetBufferSize(out uint n);
        void GetStreamLatency(out long n);
        void GetCurrentPadding(out uint n);
        void IsFormatSupported(int mode,IntPtr fmt,out IntPtr closest);
        void GetMixFormat(out IntPtr format);
        void GetDevicePeriod(out long a,out long b);
        void Start();
        void Stop();
        void Reset();
        void SetEventHandle(IntPtr ev);
        void GetService(ref Guid iid,[MarshalAs(UnmanagedType.IUnknown)]out object service);
    }
    [ComImport,Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Capture {
        void GetBuffer(out IntPtr data,out uint frames,out uint flags,out long pos,out long time);
        void ReleaseBuffer(uint frames);
        void GetNextPacketSize(out uint n);
    }
    const int N=2048, Count=32;
    sealed class Spectrum {
        readonly double[] samples=new double[N], window=new double[N], real=new double[N], imag=new double[N];
        readonly int[] edges=new int[Count+1], levels=new int[Count];
        int cursor;
        public Spectrum(int rate) {
            for(int i=0;i<N;i++) window[i]=.5-.5*Math.Cos(2*Math.PI*i/(N-1));
            for(int i=0;i<=Count;i++)
                edges[i]=Math.Min(N/2,Math.Max(i==0?1:edges[i-1]+1,(int)Math.Round(40*Math.Pow(400.0,(double)i/Count)*N/rate)));
        }
        public void Push(double value) {samples[cursor]=value; cursor=(cursor+1)%N;}
        public int[] Analyze(bool quiet) {
            for(int i=0,j=0;i<N;i++) {
                real[j]=quiet ? 0 : samples[(cursor+i)%N]*window[i];
                imag[j]=0;
                int bit=N>>1;
                while(bit!=0 && (j&bit)!=0) {j^=bit;bit>>=1;}
                j|=bit;
            }
            for(int len=2;len<=N;len*=2) {
                double c=Math.Cos(-2*Math.PI/len),s=Math.Sin(-2*Math.PI/len);
                for(int step=0;step<N;step+=len) {
                    double x=1,y=0;
                    for(int a=step;a<step+len/2;a++) {
                        int b=a+len/2;
                        double u=real[b]*x-imag[b]*y,v=real[b]*y+imag[b]*x;
                        real[b]=real[a]-u;imag[b]=imag[a]-v;
                        real[a]+=u;imag[a]+=v;
                        double t=x*c-y*s;y=x*s+y*c;x=t;
                    }
                }
            }
            for(int k=0;k<Count;k++) {
                double peak=0;
                for(int i=edges[k];i<edges[k+1];i++) peak=Math.Max(peak,real[i]*real[i]+imag[i]*imag[i]);
                double db=10*Math.Log10(peak*16/(N*N)+1e-12);
                double normalized=Math.Min(1,Math.Max(0,(db+72+k*.4)/64));
                int level=(int)(100*normalized*normalized);
                levels[k]=Math.Max(level,(int)(levels[k]*.76));
            }
            return levels;
        }
    }
    static void Drop(object obj) { if(obj!=null) Marshal.ReleaseComObject(obj); }
    public static unsafe void Run(Func<bool> running, Action<int[]> send) {
        Devices devices=(Devices)new MMDevices();
        Device device=null;
        Client client=null;
        Capture capture=null;
        IntPtr fmt=IntPtr.Zero;
        try {
            devices.GetDefaultAudioEndpoint(0,1,out device);
            string id;device.GetId(out id);
            Guid iid=typeof(Client).GUID;
            object com;
            device.Activate(ref iid,23,IntPtr.Zero,out com);
            client=(Client)com;
            client.GetMixFormat(out fmt);
            int tag=(ushort)Marshal.ReadInt16(fmt),channels=Marshal.ReadInt16(fmt,2),rate=Marshal.ReadInt32(fmt,4);
            int stride=Marshal.ReadInt16(fmt,12),bits=Marshal.ReadInt16(fmt,14);
            if(tag==65534 && Marshal.ReadInt16(fmt,16)>=22)tag=Marshal.ReadInt32(fmt,24);
            if(!((tag==3&&bits==32)||(tag==1&&(bits==16||bits==24||bits==32))) || channels<1 || stride<channels*(bits/8) || rate<8000)throw new NotSupportedException();
            client.Initialize(0,0x20000,1500000,0,fmt,IntPtr.Zero);
            iid=typeof(Capture).GUID;
            client.GetService(ref iid,out com);capture=(Capture)com;
            var fft=new Spectrum(rate);
            var clock=Stopwatch.StartNew();
            long next=0,last=-1000,check=2000;
            client.Start();
            while(running()) {
                long now=clock.ElapsedMilliseconds;
                if(now>=check) {
                    Device d;devices.GetDefaultAudioEndpoint(0,1,out d);
                    string current;
                    try {d.GetId(out current);} finally {Drop(d);}
                    if(current!=id)break;
                    check=now+2000;
                }
                uint n;capture.GetNextPacketSize(out n);
                while(n!=0) {
                    IntPtr ptr;uint frames,flags;long pos,time;
                    capture.GetBuffer(out ptr,out frames,out flags,out pos,out time);
                    try {
                        for(int i=0;i<frames;i++) {
                            double value=0;
                            if((flags&2)==0 && ptr!=IntPtr.Zero) {
                                for(int ch=0;ch<channels;ch++) {
                                    byte* p=(byte*)ptr+i*stride+ch*(bits/8);
                                    value+=tag==3 ? *(float*)p : bits==16 ? *(short*)p/32768.0 :
                                        bits==24 ? ((p[0]<<8)|(p[1]<<16)|(p[2]<<24))/2147483648.0 : *(int*)p/2147483648.0;
                                }
                            }
                            fft.Push(value/channels);
                        }
                    } finally {capture.ReleaseBuffer(frames);}
                    last=now;
                    capture.GetNextPacketSize(out n);
                }
                if(now>=next) {send(fft.Analyze(now-last>100));next=now+55;}
                Thread.Sleep(15);
            }
            client.Stop();
        } finally {
            if(fmt!=IntPtr.Zero)Marshal.FreeCoTaskMem(fmt);
            Drop(capture);Drop(client);Drop(device);Drop(devices);
        }
    }
}
