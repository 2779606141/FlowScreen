using System;
using System.IO.MemoryMappedFiles;
using System.Threading;
using Windows.Media.Control;
using Manager = Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager;

// The tray already runs for the lifetime of the controller. Exchange only a
// demand heartbeat and a signed playback timestamp, never artwork or audio.
sealed class Playback : IDisposable {
    internal readonly string Name = @"Local\FlowScreen.Playback." + Guid.NewGuid().ToString("N");
    readonly MemoryMappedFile map;
    readonly MemoryMappedViewAccessor view;
    readonly object gate=new object();
    Manager manager;
    bool busy, closed;
    internal Playback() {
        map=MemoryMappedFile.CreateNew(Name,16);
        view=map.CreateViewAccessor();
    }
    static long Now() { return DateTime.UtcNow.ToFileTimeUtc()/10000; }
    internal void Tick() {
        lock(gate) {
            if (closed || busy) return;
            if (Math.Abs((double)Now()-view.ReadInt64(0))>2000) {
                manager=null;
                view.Write(8,0L);
                return;
            }
            busy=true;
        }
        ThreadPool.QueueUserWorkItem(delegate {
            long status=0;
            try { status=Playing() ? Now() : -Now(); }
            catch (Exception) { manager=null; }
            finally {
                lock(gate) {
                    if (!closed && status!=0) view.Write(8,status);
                    busy=false;
                }
            }
        });
    }
    bool Playing() {
        if (manager==null) manager=MediaSessions.Read(Manager.RequestAsync());
        var session=MediaSessions.Pick(manager,null);
        if (session==null) return false;
        var info=session.GetPlaybackInfo();
        if (info.PlaybackStatus!=GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing)
            return false;
        string type=Convert.ToString(info.PlaybackType);
        string id=(session.SourceAppUserModelId??"").ToLowerInvariant();
        if (type=="Video") return false;
        if (type=="Music" || MediaSessions.Player(id)!="") return true;
        if (type=="") {
            var metadata=MediaSessions.Read(session.TryGetMediaPropertiesAsync());
            type=Convert.ToString(metadata.PlaybackType);
            if (type=="Video" || String.IsNullOrEmpty(metadata.Title)) return false;
            if (type=="Music") return true;
        }
        return id.Contains("spotify") || id.Contains("kugou") || id.Contains("kuwo") ||
            id.Contains("applemusic") || id.Contains("foobar2000") || id.Contains("musicbee") || id.Contains("aimp");
    }
    public void Dispose() {
        lock(gate) { closed=true;view.Dispose();map.Dispose(); }
    }
}
