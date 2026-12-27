using System;
using System.Diagnostics;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading;
class Flow480 {
 const string D="MSDISPLAYSDKWRRAPER.dll";
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr LoadLibraryEx(string file,IntPtr res,uint flags);
 [StructLayout(LayoutKind.Sequential)] public struct Mode {public int w,h,hz;}
 [StructLayout(LayoutKind.Sequential)] public struct Frame {public int w,h;public IntPtr data;}
 [UnmanagedFunctionPointer(CallingConvention.Cdecl)] public delegate void Attached(uint id, IntPtr modes, int n);
 [UnmanagedFunctionPointer(CallingConvention.Cdecl)] public delegate void Detached(uint id);
 [DllImport(D,CallingConvention=CallingConvention.Cdecl)] static extern void Wrraper_MSDisplayRegisterCallback(Attached a, Detached d);
 [DllImport(D,CallingConvention=CallingConvention.Cdecl)] static extern int Wrraper_MSDisplayStart(int logLevel,IntPtr edid);
 [DllImport(D,CallingConvention=CallingConvention.Cdecl)] static extern int Wrraper_MSDisplayStop();
 [DllImport(D,CallingConvention=CallingConvention.Cdecl)] static extern int Wrraper_MSDisplaySetVideoParam(uint id,ref Mode mode);
 [DllImport(D,CallingConvention=CallingConvention.Cdecl)] static extern int Wrraper_MSDisplaySendPicture(uint id,ref Frame frame,bool flag);
 static readonly Attached a=Attach;
 static readonly Detached d=Detach;
 static readonly ManualResetEvent found=new ManualResetEvent(false);
 static volatile bool detached;
 static uint device;
 static PanelUsb link;
 static byte[] adapted;
 static Mode mode;
 static object gate=new object();
 static void Log(string s){lock(gate) File.AppendAllText(Local("native.log"),DateTime.Now.ToString("HH:mm:ss.fff")+" "+s+Environment.NewLine);}
 static void Attach(uint id,IntPtr list,int n){
  try{
   Log("attach "+id+" modes "+n);
   if(n<=0||n>128||list==IntPtr.Zero)return;
   for(int i=0;i<n;i++){
    Mode m=(Mode)Marshal.PtrToStructure(IntPtr.Add(list,i*12),typeof(Mode));
    Log("mode "+m.w+"x"+m.h+" "+m.hz);
    if(m.w==480&&m.h==480&&m.hz==60&&!found.WaitOne(0)){
     device=id;mode=m;found.Set();
    }
   }
  }catch(Exception e){Log(e.Message);}
 }
 static void Detach(uint id){if(id==device)detached=true;Log("detach "+id);}
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct ProcEntry {
  public uint size,usage,id;public UIntPtr heap;public uint module,nThreads,parent;public int priority;public uint flags;
  [MarshalAs(UnmanagedType.ByValTStr,SizeConst=260)]public string name;
 }
 [DllImport("kernel32.dll")]static extern IntPtr CreateToolhelp32Snapshot(uint flags,uint id);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]static extern bool Process32First(IntPtr h,ref ProcEntry p);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]static extern bool Process32Next(IntPtr h,ref ProcEntry p);
 [DllImport("kernel32.dll")]static extern bool CloseHandle(IntPtr h);
 static bool Busy(){
  IntPtr h=CreateToolhelp32Snapshot(2,0);if(h==new IntPtr(-1))return true;
  try{var p=new ProcEntry();p.size=(uint)Marshal.SizeOf(typeof(ProcEntry));
   int ownId=Process.GetCurrentProcess().Id;
   if(Process32First(h,ref p))do{if(string.Equals(p.name,"JONSBO-AIO.exe",StringComparison.OrdinalIgnoreCase)
           || string.Equals(p.name,"LibrePanel.exe",StringComparison.OrdinalIgnoreCase)
           || string.Equals(p.name,"libre-panel.exe",StringComparison.OrdinalIgnoreCase)
           || string.Equals(p.name,"Flow480.exe",StringComparison.OrdinalIgnoreCase) && p.id!=ownId)return true;}while(Process32Next(h,ref p));
   return false;
  }finally{CloseHandle(h);}
 }
 static int Main(string[] argv){
  try{
   Directory.SetCurrentDirectory(AppDomain.CurrentDomain.BaseDirectory);
   Environment.SetEnvironmentVariable("FLOWSCREEN_DESKTOP_HOME",Path.GetFullPath(".."));
   if(argv.Length>0&&argv[0]=="preview"){Preview();return 0;}
   if(argv.Length>0&&argv[0]=="stop"){File.WriteAllText("stop.flag","1");return 0;}
   bool first;
   using(var guard=new Mutex(true,@"Local\FlowScreen.TX480",out first)){
    if(!first||Busy()){Log("busy");return 2;}
    if(argv.Length>0 && argv[0]=="recover" && File.Exists("stop.flag"))return 0;
    File.Delete("stop.flag");
    Log("begin pid "+Process.GetCurrentProcess().Id);
    using(var usb=new PanelUsb()){
     if(usb.Native){
      usb.Probe();
      Log("WinUSB identified "+usb.panel);
      if(usb.panel.width!=480 || usb.panel.height!=480)
       adapted=new byte[4*usb.panel.width*usb.panel.height];
      link=usb;
      usb.Start();
      return Play();
     }
    }
    Log("HidUsb + libusb0: original SDK");
    string path=File.ReadAllText("sdk.path").Trim();
    if(!File.Exists(path)||!Path.GetFileName(path).Equals(D,StringComparison.OrdinalIgnoreCase))return 3;
    using(var sha=System.Security.Cryptography.SHA256.Create())using(var f=File.OpenRead(path)){
     if(BitConverter.ToString(sha.ComputeHash(f)).Replace("-","")!="63E55470EA068FAADFFB70BDA4F5AFDADAD36CDD521E803AEAEF6B7F6B2C6A04")throw new InvalidDataException("unexpected SDK version");
    }
    if(LoadLibraryEx(path,IntPtr.Zero,0x900)==IntPtr.Zero){Log("load error "+Marshal.GetLastWin32Error());return 3;}
    Log("loaded");
    var ed=Timing();Log("timings 8; target VIC143");
    var mem=GCHandle.Alloc(ed,GCHandleType.Pinned);
    Wrraper_MSDisplayRegisterCallback(a,d);
    Log("registered");
    int result=Wrraper_MSDisplayStart(1,mem.AddrOfPinnedObject());
    Log("start "+result);
    try{
     if(!found.WaitOne(5500)){Log("no display");return 4;}
     Thread.Sleep(200);
     if(detached||Busy())return 0;
     return Play();
    }finally{
     Log("stopping");
     Log("stop "+Wrraper_MSDisplayStop());
     mem.Free();
    }
   }
  }catch(InvalidDataException e){Log(e.Message);return 9;}
   catch(Exception e){Log(e.ToString());return 5;}
 }

 const int Band=480*192*4;
 static byte[] frame=new byte[480*480*4],ribbon=new byte[Band],header=new byte[48];
 static string page="glass";
 static string folder=".";
 static string Local(string name){return Path.Combine(folder,name);}
 static Stream requests,responses;
 static volatile bool closing;
 static Thread sender;
 static bool previewMode;
 static readonly ManualResetEvent cancel=new ManualResetEvent(false);

 // WinUSB uses a launcher thread and the controller's redirected streams.
 // Driver DLLs remain in a separate executable and never load into the tray.
 internal static void StartEmbedded(string home,Process controller){
  if(sender!=null)throw new InvalidOperationException("Sender already running");
  folder=Path.Combine(home,"tx480");
  requests=controller.StandardInput.BaseStream;
  responses=controller.StandardOutput.BaseStream;
  closing=false;cancel.Reset();
  File.Delete(Local("stop.flag"));
  sender=new Thread(new ThreadStart(delegate{
   try{
    int retry=0;
    while(!closing && !controller.HasExited){
     if(File.Exists(Local("stop.flag")))break;
     long started=timer.ElapsedMilliseconds;
     int rc=EmbeddedAttempt();
     if(closing||controller.HasExited||rc==0)break;
     if(rc==2||rc==9){SendCommand(rc==2?'B':'X');break;}
     if(timer.ElapsedMilliseconds-started>15000)retry=0;
     if(retry>=6){SendCommand('F');break;}
     if(cancel.WaitOne(Math.Min(60000,2000<<retry++)))break;
    }
   }catch(Exception e){
    if(!closing)try{Log("sender stopped: "+e.Message);SendCommand('F');}catch{}
   }
  }));
  sender.IsBackground=true;
  sender.Start();
 }
 internal static void StopEmbedded(){
  if(sender==null)return;
  closing=true;cancel.Set();
  if(!sender.Join(8000))throw new TimeoutException("USB sender still stopping");
  sender=null;requests=null;responses=null;
 }
 static int EmbeddedAttempt(){
  bool first;
  using(var guard=new Mutex(true,@"Local\FlowScreen.TX480",out first)){
   if(!first||Busy())return 2;
   try{
    using(var usb=new PanelUsb()){
     if(!usb.Native)return 9;
     usb.Probe();
     Log("WinUSB integrated "+usb.panel);
     adapted=usb.panel.width==480&&usb.panel.height==480?null:new byte[4*usb.panel.width*usb.panel.height];
     page="glass";link=usb;
     if(closing)return 0;
     usb.Start();
     return Play();
    }
   }catch(InvalidDataException e){Log(e.Message);return 9;}
    catch(Exception e){Log("USB retry: "+e.Message);return 5;}
    finally{link=null;adapted=null;}
  }
 }
 static void SendCommand(char cmd){requests.WriteByte((byte)cmd);requests.Flush();}
 static byte[] Timing(){
  var b=File.ReadAllBytes("timing.bin");
  if(b.Length!=904||BitConverter.ToInt32(b,0)!=2||BitConverter.ToInt32(b,132)!=8||BitConverter.ToInt32(b,136)!=143||BitConverter.ToInt32(b,152)!=480||BitConverter.ToInt32(b,156)!=480)throw new InvalidDataException("timing");
  return b;
 }
 static int cpu=-1,gpu=-1;
 static Process worker;
 static long generation;
 static Stopwatch timer=Stopwatch.StartNew();
 static unsafe void Pack(IntPtr dest){
  // Each source pixel (x,y) maps to (479-y,x); no scaling or second strip.
  uint* q=(uint*)dest;
  fixed(byte* src=frame){
   uint* p=(uint*)src;
   for(int x=0;x<480;x++)for(int y=0;y<480;y++)q[480*x+479-y]=p[x+480*y]|0xff000000u;
  }
 }
 static void ReadFull(Stream s,byte[] buf){
  int pos=0;
  while(pos<buf.Length){int got=s.Read(buf,pos,buf.Length-pos);if(got<1)throw new EndOfStreamException();pos+=got;}
 }
 static void StopRenderer(){
  if(requests!=null){
   try{SendCommand('D');}catch(IOException){}
   return;
  }
  try{if(worker!=null){worker.StandardInput.Close();worker.Dispose();}}catch{}worker=null;
 }
 static bool Receive(Stream input){
  ReadFull(input,header);
  generation=BitConverter.ToInt64(header,0);
  if(generation<0){Log("renderer deferred frame");return false;}
  page=System.Text.Encoding.ASCII.GetString(header,8,32).TrimEnd('\0');
  cpu=BitConverter.ToInt32(header,40);
  gpu=BitConverter.ToInt32(header,44);
  ReadFull(input,frame);
  if(adapted!=null)ReadFull(input,adapted);
  return true;
 }
 static bool Render(){
  char command=previewMode?'P':(adapted==null?'R':'T');
  if(requests!=null){
   SendCommand(command);
   return Receive(responses);
  }
  try{
   if(worker==null||worker.HasExited){
    StopRenderer();
    var info=new ProcessStartInfo(File.ReadAllText("python.path").Trim(),"-B -u -m flowscreen.desktop.renderer");
    info.CreateNoWindow=true;info.UseShellExecute=false;info.RedirectStandardInput=true;info.RedirectStandardOutput=true;
    worker=Process.Start(info);
    Log("renderer pid "+worker.Id);
   }
   var current=worker;
   using(var timeout=new Timer(delegate(object unused){
    try{if(!current.HasExited)current.Kill();}catch{}
   },null,6500,Timeout.Infinite)){
    var writer=current.StandardInput.BaseStream;
    writer.WriteByte((byte)command);writer.Flush();
    return Receive(current.StandardOutput.BaseStream);
   }
  }catch(Exception ex){Log("renderer retry "+ex.Message);StopRenderer();return false;}
 }
 static void Preview(){
  Timing();previewMode=true;
  try{if(!Render())throw new InvalidDataException("preview");}finally{StopRenderer();}
  if(page=="glass"){
   using(var fs=File.OpenRead("ribbon480.bin"))ReadFull(fs,ribbon);
   Buffer.BlockCopy(ribbon,0,frame,144*480*4,Band);
  }
  byte[] original=(byte[])frame.Clone();
  var buf=Marshal.AllocHGlobal(frame.Length);
  try{
   for(int i=0;i<480*480;i++)Buffer.BlockCopy(BitConverter.GetBytes(i),0,frame,i*4,4);
   Pack(buf);
   for(int i=0;i<480*480;i++)if((Marshal.ReadInt32(buf,4*((i%480)*480+479-i/480))&0xffffff)!=i)throw new Exception("rotation");
   frame=original;Pack(buf);
   using(var pic=new Bitmap(480,480,1920,PixelFormat.Format32bppArgb,buf)){
    pic.RotateFlip(RotateFlipType.Rotate270FlipNone);pic.Save("preview.png",ImageFormat.Png);
   }
   Log("offline timing and rotation 230400/230400");
  }finally{Marshal.FreeHGlobal(buf);}
 }
 const string Settings=@"..\studio\settings.json";
 static long ConfigStamp(){try{return File.GetLastWriteTimeUtc(Local(Settings)).Ticks;}catch{return 0;}}
 static bool DisplayOff(){return PanelPower.Dark();}
 static int Play(){
  PanelPower.Start();
  if(link==null){
  int setup=Wrraper_MSDisplaySetVideoParam(device,ref mode);
  Log("mode set "+mode.w+"x"+mode.h+"@"+mode.hz+" rc "+setup);
  if(mode.w!=480||mode.h!=480||setup!=0)return 6;
  Thread.Sleep(180);
  }

  IntPtr[] buffers=new IntPtr[3];
  try{
   if(link==null)for(int i=0;i<3;i++)buffers[i]=Marshal.AllocHGlobal(frame.Length);
   var pic=new Frame{w=480,h=480};
   long next=0,poll=0,report=0,start=0,check=0,busyAt=0,stamp=-1;
   bool fresh=false,asleep=false;
   int failures=0,sent=0,slot=0;
   using(var map=System.IO.MemoryMappedFiles.MemoryMappedFile.CreateOrOpen(@"Local\Flow480Studio_v2",64+Band))
   using(var ack=map.CreateViewAccessor())
   using(var animation=new FileStream(Local("ribbon480.bin"),FileMode.Open,FileAccess.Read,FileShare.Read,4096,FileOptions.SequentialScan)){
    while(!detached && !closing){
     long now=timer.ElapsedMilliseconds;
     if(now>=check){
      if(File.Exists(Local("stop.flag"))||(now>=busyAt&&Busy())){Log("release requested");break;}
      if(now>=busyAt)busyAt=now+400;
      if(DisplayOff()){
       if(!asleep){
        asleep=true;ack.Write(0,0L);ack.Write(24,1);
        StopRenderer();
        if(link!=null)link.Send(new byte[4*link.panel.width*link.panel.height]);
        Log("Flow480 paused: panel dark; renderer stopped");
       }
       Thread.Sleep(220);continue;
      }
      if(asleep){
       asleep=false;ack.Write(24,0);fresh=true;poll=next=report=0;sent=0;start=now;
       Log("Flow480 resumed: refresh settings and sensors");
      }
      if(ConfigStamp()!=stamp){next=0;fresh=true;}
      check=now+85;
     }
     if(now<next){Thread.Sleep((int)Math.Min(check-now,next-now));continue;}
     if(now>=poll){
      poll=now+990;fresh=true;
     }
     if(fresh || (adapted!=null && page=="glass") || page.StartsWith("v",StringComparison.Ordinal)){
      long requested=ConfigStamp();
      string prior=page;
      if(!Render()){Thread.Sleep(400);continue;}
      if(ConfigStamp()!=requested){check=0;continue;}
      if(page!=prior||stamp!=requested){Log("select "+page+" generation "+generation);report=0;}
      stamp=requested;
     }
     if(page=="glass"){
      long offset=(timer.ElapsedMilliseconds*15/1000%150)*Band;
      if(animation.Position!=offset)animation.Position=offset;
      ReadFull(animation,ribbon);
      Buffer.BlockCopy(ribbon,0,frame,144*480*4,Band);
     }
     if(fresh && DisplayOff()){check=0;continue;}
     int rc=0;
     if(link!=null)link.Send(adapted??frame);
     else {
      pic.data=buffers[slot];slot=(slot+1)%3;Pack(pic.data);
      rc=Wrraper_MSDisplaySendPicture(device,ref pic,false);
     }
     if(rc!=0){Log("error "+rc);if(++failures>3)return 8;Thread.Sleep(200);continue;}
     failures=0;sent++;
     if(fresh){
      // Publish the exact center strip and sensor values only after USB accepts the frame.
      ack.Write(0,0L);ack.Write(8,generation);ack.Write(16,cpu);ack.Write(20,gpu);
      if(page!="glass")ack.WriteArray<byte>(64,frame,144*480*4,Band);
      ack.Write(28,link==null?1:2);
      ack.Write(32,link==null?480:link.panel.width);
      ack.Write(36,link==null?480:link.panel.height);
      ack.Write(40,link==null?90:link.panel.rotation);
      ack.Write(0,DateTime.UtcNow.Ticks);
      fresh=false;
     }
     if(now>=report){
      Log(page+" CPU "+cpu+" GPU "+gpu+" frames "+sent+" in "+(now-start)+"ms rc "+rc);
      sent=0;report=now+(now<9000?2000:now<180000?10000:90000);start=now;
     }
     now=timer.ElapsedMilliseconds;
     next=page=="glass" || page.StartsWith("v",StringComparison.Ordinal)
          ? ((now*15/1000+1)*1000+14)/15 : poll;
    }
   }
  }finally{
   StopRenderer();

   Thread.Sleep(180);foreach(var b in buffers)if(b!=IntPtr.Zero)Marshal.FreeHGlobal(b);
  }
  return 0;
 }
}
