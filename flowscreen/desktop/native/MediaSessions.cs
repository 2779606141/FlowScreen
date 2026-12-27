using System;
using System.Threading;
using Windows.Foundation;
using Windows.Media.Control;
using Session = Windows.Media.Control.GlobalSystemMediaTransportControlsSession;
using Manager = Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager;

// Shared selection rules for the tray watcher and the visualizer.
static class MediaSessions {
    internal static T Read<T>(IAsyncOperation<T> task) {
        for (int i=0;i<250 && task.Status==AsyncStatus.Started;i++) Thread.Sleep(8);
        if (task.Status==AsyncStatus.Started) {task.Cancel();throw new TimeoutException();}
        return task.GetResults();
    }
    internal static string Player(string source) {
        string id=(source??"").ToLowerInvariant();
        if (id.Contains("qqmusic") || id.Contains("qq音乐")) return "qq";
        if (id.Contains("cloudmusic") || id.Contains("neteasemusic") ||
            id.Contains("netease.music") || id.Contains("网易云音乐")) return "netease";
        return "";
    }
    static bool PlayingMusic(Session s) {
        try {
            if (s==null || Player(s.SourceAppUserModelId)=="") return false;
            var info=s.GetPlaybackInfo();
            return info.PlaybackStatus==GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing
                && Convert.ToString(info.PlaybackType)!="Video";
        } catch (Exception) { return false; } // Session vanished during enumeration.
    }
    internal static Session Pick(Manager manager, Session current) {
        var primary=manager.GetCurrentSession();
        // Keep Windows' choice on a tie. A paused app must not hide a playing one.
        if (PlayingMusic(primary)) return primary;
        try {
            Session first=null;
            foreach (var candidate in manager.GetSessions()) {
                if (!PlayingMusic(candidate)) continue;
                if (candidate==current) return candidate;
                if (first==null) first=candidate;
            }
            if (first!=null) return first;
        } catch (Exception) {}
        return primary;
    }
}
