using System;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Windows.Foundation;
using Windows.Media.Control;
using Windows.Storage.Streams;
using Session = Windows.Media.Control.GlobalSystemMediaTransportControlsSession;
using Manager = Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager;

// Child of the desktop process. Only metadata, a thumbnail and normalized bands leave it.
static class FlowMusic {
    static readonly object gate = new object();
    static readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength=13000000 };
    static readonly AutoResetEvent changed = new AutoResetEvent(false);
    static volatile bool visual, listen, running=true;
    static volatile bool dirty=true;
    static Session current;
    static string lastKey="";
    static DateTime retry;
    static void Changed(Session s, MediaPropertiesChangedEventArgs e) { dirty=true;changed.Set(); }
    static void Status(Session s, PlaybackInfoChangedEventArgs e) { changed.Set(); }
    static void Timeline(Session s, TimelinePropertiesChangedEventArgs e) { changed.Set(); }
    static void Follow(Session session) {
        if (current==session) return;
        if (current!=null) {
            try { current.MediaPropertiesChanged-=Changed;current.PlaybackInfoChanged-=Status;current.TimelinePropertiesChanged-=Timeline; }
            catch (Exception) {}
        }
        current=session;dirty=true;lastKey="";
        if (session!=null) {
            try { session.MediaPropertiesChanged+=Changed;session.PlaybackInfoChanged+=Status;session.TimelinePropertiesChanged+=Timeline; }
            catch (Exception) {}
        }
    }
    static string Cover(IRandomAccessStreamReference thumb) {
        if (thumb==null) return "";
        using (var stream=MediaSessions.Read(thumb.OpenReadAsync())) {
            if (stream.Size==0 || stream.Size>8000000) return "";
            using (var reader=new DataReader(stream.GetInputStreamAt(0))) {
                uint count=MediaSessions.Read(reader.LoadAsync((uint)stream.Size));
                byte[] bytes=new byte[count];
                reader.ReadBytes(bytes);
                return Convert.ToBase64String(bytes);
            }
        }
    }
    public static void Send(object data) {
        lock(gate) {
            try {Console.WriteLine(json.Serialize(data));}
            catch (IOException) { Environment.Exit(0); }
        }
    }
    static void Media() {
        Manager manager=null;
        DateTime next=DateTime.MinValue;
        GlobalSystemMediaTransportControlsSessionMediaProperties media=null;
        while(running) {
            try {
                if(manager==null) {
                    manager=MediaSessions.Read(Manager.RequestAsync());
                    manager.CurrentSessionChanged+=(m,e)=>{dirty=true;changed.Set();};
                }
                Follow(MediaSessions.Pick(manager,current));
                if (current==null) Send(new { idle=true });
                else {
                    bool metadataChanged=dirty;
                    bool refresh=metadataChanged || media==null || DateTime.UtcNow>=next;
                    if(refresh) {
                        dirty=false;
                        media=MediaSessions.Read(current.TryGetMediaPropertiesAsync());
                        next=DateTime.UtcNow.AddSeconds(5);
                    }
                    var info=current.GetPlaybackInfo();
                    var title=media.Title??"";
                    var artist=media.Artist??"";
                    var source=current.SourceAppUserModelId??"";
                    string type=Convert.ToString(info.PlaybackType??media.PlaybackType);
                    bool playing=info.PlaybackStatus==GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
                    double position=0,duration=0,rate=info.PlaybackRate??1;
                    try {
                        var t=current.GetTimelineProperties();
                        duration=(t.EndTime-t.StartTime).TotalSeconds;
                        position=(t.Position-t.StartTime).TotalSeconds;
                        double elapsed=(DateTimeOffset.UtcNow-t.LastUpdatedTime).TotalSeconds;
                        if(playing && elapsed>0 && elapsed<86400) position+=elapsed*rate;
                    } catch(Exception) {}
                    string key=source+"\n"+title+"\n"+artist+"\n"+media.AlbumTitle;
                    bool replace=key!=lastKey;
                    string cover=null;
                    if(replace) { lastKey=key;retry=DateTime.MinValue; }
                    if(visual && (DateTime.UtcNow>=retry || (metadataChanged && retry!=DateTime.MaxValue))) {
                        try {cover=Cover(media.Thumbnail);} catch (Exception) {cover="";}
                        retry=String.IsNullOrEmpty(cover) ? DateTime.UtcNow.AddSeconds(3) : DateTime.MaxValue;
                    }
                    if(!visual) retry=DateTime.MinValue;
                    Send(new { title,artist,album=media.AlbumTitle??"",source,player=MediaSessions.Player(source),type,playing,position,duration,rate,cover,replace });
                }
            } catch(Exception) { Follow(null);manager=null;media=null;Send(new {idle=true,error=true});Thread.Sleep(700); }
            Thread.Sleep(90);
            changed.WaitOne(710);
        }
    }
    static void Sound() {
        while(running) {
            if (!listen) {Thread.Sleep(150); continue;}
            try { Loopback.Run(()=>running && listen, bands=>Send(new {bands})); }
            catch(Exception) {Send(new { bands=new int[32], unavailable=true });Thread.Sleep(1600);}
        }
    }
    static void Main() {
        Console.OutputEncoding=new UTF8Encoding(false);
        new Thread(Media){IsBackground=true}.Start();
        new Thread(Sound){IsBackground=true}.Start();
        string line;
        while((line=Console.ReadLine())!=null) {
            visual=line!="watch";listen=line=="bands";
            changed.Set();
        }
        running=false;
    }
}
