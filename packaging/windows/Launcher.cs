using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;
using System.Windows.Forms;

sealed class Launcher : IDisposable {
    const string Title = "FlowScreen";
    const string QuitEvent = @"Local\FlowScreen.Standalone.Exit";
    const string Dll = "MSDISPLAYSDKWRRAPER.dll";
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    readonly string home;
    readonly NotifyIcon tray = new NotifyIcon();
    readonly ContextMenuStrip menu = new ContextMenuStrip();
    readonly ToolStripMenuItem device, ai;
    readonly Playback playback = new Playback();
    Process child;
    volatile bool exitRequested;
    bool embedded;
    string url;
    string Saved { get { return Path.Combine(home, "device.path"); } }
    bool Linked { get { return child == null ? File.Exists(Saved) : connected; } }
    bool connected;
    bool Codex { get { return File.Exists(Path.Combine(home, "desktop.local.json")) &&
        File.ReadAllText(Path.Combine(home, "desktop.local.json")).Contains("\"codex\""); } }

    Launcher(string path) {
        home = path;
        Directory.CreateDirectory(home);
        menu.Items.Add("打开控制台", null, delegate { Open(); });
        device = new ToolStripMenuItem("连接水冷屏…", null, delegate { Connect(); });
        ai = new ToolStripMenuItem("启用 Codex…", null, delegate { ToggleAI(); });
        menu.Items.Add(device);
        menu.Items.Add(ai);
        var sensors = new ToolStripMenuItem("硬件传感器");
        sensors.DropDownItems.Add("安装或修复采集服务…", null, delegate { Sensors("install"); });
        sensors.DropDownItems.Add("卸载采集服务…", null, delegate { Sensors("remove"); });
        menu.Items.Add(sensors);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("退出 FlowScreen", null, delegate { Application.Exit(); });
        tray.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += delegate { Open(); };
    }

    void Sensors(string mode) {
        try {
            var info = new ProcessStartInfo(Path.Combine(Root, "FlowScreenSensorSetup.exe"), mode) {
                Verb = "runas", UseShellExecute = true
            };
            using (var p=Process.Start(info)) {
                p.WaitForExit();
                if (p.ExitCode==0) MessageBox.Show(mode=="install" ? "服务已启用。打开自由布局，选择添加传感器。" : "已卸载采集服务，保留现有布局。",Title);
            }
        } catch (Exception e) { MessageBox.Show(e.Message, Title); }
    }

    ProcessStartInfo Command(string args) {
        var info = new ProcessStartInfo(Path.Combine(Root, @"runtime\pythonw.exe"), "-B -u -m flowscreen.desktop" + args);
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.WorkingDirectory = home;
        info.EnvironmentVariables["FLOWSCREEN_DESKTOP_HOME"] = home;
        info.EnvironmentVariables["FLOWSCREEN_PLAYBACK"] = playback.Name;
        info.EnvironmentVariables.Remove("FLOWSCREEN_HOST");
        info.EnvironmentVariables.Remove("FLOWSCREEN_MAP_SUFFIX");
        return info;
    }

    void Start(string sdk) {
        var info = Command(".bundle " + (sdk == null ? "preview" : "device"));
        if (sdk != null) info.EnvironmentVariables["FLOWSCREEN_SDK"] = sdk;
        embedded = sdk == "auto" && HasWinUsb();
        info.EnvironmentVariables["FLOWSCREEN_EMBEDDED"] = embedded ? "1" : "0";
        info.RedirectStandardInput = info.RedirectStandardOutput = info.RedirectStandardError = true;
        var errors = new StringBuilder();
        int port = 0;
        using (var done = new ManualResetEvent(false)) {
            child = new Process { StartInfo = info };
            DataReceivedEventHandler log = (s,e) => {
                if (e.Data != null) lock(errors) if(errors.Length < 8192) errors.AppendLine(e.Data);
            };
            DataReceivedEventHandler messages = (s,e) => {
                if (e.Data == "EXIT" && s == child) exitRequested = true;
                if (e.Data == null || (e.Data.StartsWith("READY ") && Int32.TryParse(e.Data.Substring(6), out port))) {
                    try { done.Set(); } catch (ObjectDisposedException) {}
                }
            };
            child.ErrorDataReceived += log;
            if (embedded) child.ErrorDataReceived += messages;
            else child.OutputDataReceived += messages;
            try { child.Start(); }
            catch {
                child.Dispose();
                child = null;
                throw new Exception("启动失败。请先完整解压 ZIP，并保留 FlowScreen.exe 旁的 runtime 文件夹。");
            }
            child.BeginErrorReadLine();
            if (!embedded) child.BeginOutputReadLine();
            if (!done.WaitOne(30000) || port < 1 || port > 65535 || child.HasExited) {
                Stop();
                lock(errors) File.WriteAllText(Path.Combine(home, "startup.log"), errors.ToString());
                throw new Exception(sdk == null ? "预览未启动。请完整解压 ZIP，并检查系统中文字体。\n" + home + @"\startup.log" :
                    "无法启动实屏模式。请检查原厂 DLL 版本，退出其他控制程序并确认 17863 端口空闲。");
            }
        }
        if (embedded) Flow480.StartEmbedded(home,child);
        connected = sdk != null;
        url = "http://127.0.0.1:" + port + "/";
        tray.Text = sdk == null ? "FlowScreen · 本机预览" : "FlowScreen · 实屏模式";
        device.Text = sdk == null ? "自动识别 USB 屏幕…" : "断开实屏，切回预览";
        ai.Text = Codex ? "停用 Codex 会话读取" : "启用 Codex 会话读取…";
    }

    void Stop() {
        if (child == null) return;
        if (embedded) Flow480.StopEmbedded();
        if (!child.HasExited) {
            child.StandardInput.Close();
            if (!child.WaitForExit(10000)) throw new Exception("程序仍在关闭，请稍后重试。");
        }
        child.WaitForExit();
        child.Dispose();
        child = null;
    }

    void Open() {
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch { MessageBox.Show("请在浏览器中打开 " + url, Title); }
    }

    void Switch(string sdk, bool background = false) {
        bool disconnect = sdk == null;
        Stop();
        if (sdk != null) {
            try {
                if (Process.GetProcessesByName("JONSBO-AIO").Length > 0 ||
                    Process.GetProcessesByName("Flow480").Length > 0 ||
                    Process.GetProcessesByName("LibrePanel").Length > 0 ||
                    Process.GetProcessesByName("libre-panel").Length > 0)
                    throw new Exception("请先退出其他水冷屏控制程序。");
                if (HasWinUsb()) sdk = "auto";
                else if (sdk == "auto" || !File.Exists(sdk)) {
                    string localDll = Path.Combine(Local, @"JONSBO-AIO\dll\x64", Dll);
                    sdk = File.Exists(localDll) ? localDll : "auto";
                }
                Start(sdk);
                if (sdk != "auto" || !File.Exists(Saved)) File.WriteAllText(Saved, sdk);
            } catch (Exception e) {
                Stop();
                MessageBox.Show(e.Message + "\n已选择本机预览。", Title);
                sdk = null;
            }
        }
        if (sdk == null) {
            if (disconnect) File.Delete(Saved);
            Start(null);
        }
        if (!background) Open();
    }

    static bool HasWinUsb() {
        using (var root = Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Enum\USB\VID_345F&PID_9132&MI_03")) {
            if (root != null) foreach (var name in root.GetSubKeyNames())
                using (var key = root.OpenSubKey(name))
                    if (key != null && String.Equals(key.GetValue("Service") as string,"WinUSB",StringComparison.OrdinalIgnoreCase)) return true;
        }
        return false;
    }

    void Connect() {
        if (Linked) { Switch(null); return; }
        if (MessageBox.Show("支持 TX-360 原厂驱动及已适配的 MS9132 WinUSB 屏。请先退出其他控制程序。\n启用 USB 输出和右 Ctrl + 左右键，并在下次启动时沿用？", Title,
            MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        string sdk = Path.Combine(Local, @"JONSBO-AIO\dll\x64", Dll);
        if (HasWinUsb()) { Switch("auto"); return; }
        if (!File.Exists(sdk)) {
            using (var dialog = new OpenFileDialog { Title = "选择原厂安装目录中的 " + Dll, Filter = "MSDisplay|" + Dll, RestoreDirectory = true }) {
                if (dialog.ShowDialog() != DialogResult.OK) return;
                sdk = dialog.FileName;
            }
        }
        Switch(sdk);
    }

    void ToggleAI() {
        bool enable = !Codex;
        string args = " disable-codex";
        if (enable) {
            if (MessageBox.Show("允许只读访问本机 Codex 会话？任务标题、进度和回答摘要可能显示在浏览器和水冷屏上，旁人也能看到。", Title,
                MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".codex");
            if (!File.Exists(Path.Combine(dir, "state_5.sqlite"))) {
                using (var dialog = new FolderBrowserDialog { Description = "请选择含 state_5.sqlite 的 Codex 目录" }) {
                    if (dialog.ShowDialog() != DialogResult.OK) return;
                    dir = dialog.SelectedPath;
                }
            }
            args = " enable-codex --codex \"" + dir + "\"";
        }
        using (var proc = Process.Start(Command(args))) {
            proc.WaitForExit();
            if (proc.ExitCode != 0) { MessageBox.Show("设置失败，请检查本机 Codex 目录。", Title); return; }
        }
        Switch(Linked ? File.ReadAllText(Saved) : null);
    }

    public void Dispose() {
        tray.Visible = false;
        tray.Dispose();
        menu.Dispose();
        playback.Dispose();
        Stop();
    }

    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 1 && args[0] == "--self-test";
        bool background = args.Length == 1 && args[0] == "--background";
        Application.EnableVisualStyles();
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
        try {
            if (args.Length == 1 && args[0] == "--exit") {
                EventWaitHandle signal;
                if (EventWaitHandle.TryOpenExisting(QuitEvent, out signal))
                    using (signal) signal.Set();
                return 0;
            }
            if (test) {
                string tmp = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(), "FlowScreen-" + Guid.NewGuid().ToString("N"))).FullName;
                try {
                    using (var app = new Launcher(tmp))
                    using (var http = new WebClient { Proxy = null }) {
                        app.Start(null);
                        string state = http.DownloadString(app.url + "api/state");
                        return state.Contains("FlowScreen Desktop") && state.Contains("simulator") &&
                            http.DownloadString(app.url).Contains("FlowScreen") ? 0 : 2;
                    }
                } finally { Directory.Delete(tmp, true); }
            }
            bool first;
            using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\FlowScreen.Standalone.Open", out first)) {
                if (!first) { if (!background) show.Set(); return 0; }
                using (var quit = new EventWaitHandle(false, EventResetMode.AutoReset, QuitEvent))
                using (var app = new Launcher(Path.Combine(Local, "FlowScreen", "Standalone")))
                using (var timer = new System.Windows.Forms.Timer { Interval = 600 }) {
                    app.Switch(app.Linked ? File.ReadAllText(app.Saved) : null, background);
                    app.tray.Visible = true;
                    timer.Tick += delegate {
                        app.playback.Tick();
                        if (app.exitRequested || quit.WaitOne(0)) {
                            timer.Stop();
                            Application.Exit();
                        } else if (app.child != null && app.child.HasExited) {
                            timer.Stop();
                            MessageBox.Show("控制台已停止，请重新打开 FlowScreen。", Title);
                            Application.Exit();
                        } else if (show.WaitOne(0)) app.Open();
                    };
                    timer.Start();
                    Application.Run();
                }
            }
            return 0;
        } catch (Exception e) {
            if (!test) MessageBox.Show(e.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
