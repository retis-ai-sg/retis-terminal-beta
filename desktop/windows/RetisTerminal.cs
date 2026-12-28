// Retis Terminal for Windows: a tray app that starts the Terminal and shows it in windows of its own (RetisWindows.cs).
//
// The Terminal itself is Python (kit\) run with the bundled Python (python\RetisRuntime.exe: python.exe under a Retis
// name and version information, so Windows names Retis Terminal wherever it shows the program). This shell only keeps the
// vault key with Windows DPAPI, asks kit\retis_desktop.py to start, stop, report and check for updates, and opens the
// address it prints in the Terminal's window, as the Mac app does (Alvin, 2026-12-22: "build windows and phema as the
// same ui of mac app"); Open in Browser still opens it in the default browser. The address carries this launch's
// local-access secret, so it goes straight to the window or the browser and is never shown.
//
// Written for the C# 5 compiler that ships with .NET Framework 4.8 on every Windows 10 and 11:
//   csc /target:winexe /platform:x64 /win32icon:RetisTerminal.ico /win32manifest:RetisTerminal.manifest
//       /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Security.dll /r:System.Web.Extensions.dll
//       /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll
//       /out:RetisTerminal.exe RetisTerminal.cs RetisWindows.cs
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace Retis
{
    /// The tray and its windows speak the Terminal's language (Alvin, D17 "Follow Terminal"): Traditional Chinese, Simplified
    /// Chinese or English; the Terminal's Japanese, Spanish and French show them in English. The Terminal writes the
    /// language a person chose to ui-language.json in its folder (runtime.py remember_language); until it has one, the
    /// account's first Windows language, else the display language. Public so the build can check LanguageOf.
    public static class Words
    {
        public static string LanguageOf(CultureInfo culture)
        {
            // zh-CN's parents are zh-CHS and zh-Hans, zh-TW's zh-CHT and zh-Hant: the script decides, whichever name.
            for (CultureInfo c = culture; !string.IsNullOrEmpty(c.Name); c = c.Parent)
            {
                switch (c.Name.ToLowerInvariant())
                {
                    case "zh-hans": case "zh-chs": case "zh-cn": case "zh-sg": return "zh-Hans";
                    case "zh-hant": case "zh-cht": case "zh-tw": case "zh-hk": case "zh-mo": return "zh-Hant";
                }
            }
            return culture.Name.StartsWith("zh", StringComparison.OrdinalIgnoreCase) ? "zh-Hant" : "en";
        }

        /// A Terminal language as the tray's: its two Chinese, else English.
        public static string FromTerminal(string code)
        {
            return code == "zh-Hant" || code == "zh-Hans" ? code : "en";
        }

        static string language;
        /// A developer's run speaks the language it names (--ui-language): the Terminal's file is not read.
        public static bool Fixed;
        /// Whether the Terminal has a language a person chose: its file names one.
        public static bool Chosen { get; private set; }

        static string LanguageFile
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Retis Terminal", "terminal", "ui-language.json"); }
        }

        /// Read the language again (the menu as it opens, and an update check's answer); true when it changed.
        public static bool Refresh()
        {
            string chosen = null;
            if (!Fixed)
            {
                try
                {
                    Dictionary<string, object> value = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(LanguageFile, Encoding.UTF8));
                    object code;
                    if (value != null && value.TryGetValue("uiLanguage", out code) && code is string && ((string)code).Length > 0) chosen = (string)code;
                }
                catch (Exception) { }
            }
            string was = language;
            Chosen = chosen != null;
            language = chosen != null ? FromTerminal(chosen) : (Fixed ? null : AccountLanguage()) ?? LanguageOf(CultureInfo.CurrentUICulture);
            return was != null && was != language;
        }

        /// The account's first language (Settings, Language), which a single-language Windows keeps apart from its
        /// display language; null when it can't be read.
        static string AccountLanguage()
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(@"Control Panel\International\User Profile"))
                {
                    string[] list = key == null ? null : key.GetValue("Languages") as string[];
                    if (list != null && list.Length > 0 && !string.IsNullOrEmpty(list[0])) return LanguageOf(CultureInfo.GetCultureInfo(list[0]));
                }
            }
            catch (Exception) { }
            return null;
        }

        /// zh-Hant, zh-Hans or en: the language the tray speaks now (a page's lang). Read at the first word, never
        /// earlier, so a developer's --ui-language is set first.
        public static string Current
        {
            get
            {
                if (language == null) Refresh();
                return language;
            }
        }

        public static string T(string hant, string hans, string en)
        {
            string now = Current;
            return now == "zh-Hant" ? hant : now == "zh-Hans" ? hans : en;
        }
    }

    /// The key that encrypts saved API keys and sessions in the Terminal's vault, protected for this Windows user.
    static class VaultKey
    {
        public static string Load(string folder)
        {
            string path = Path.Combine(folder, "vault-key.dpapi");
            if (File.Exists(path))
            {
                // A key that can't be read stops the app: it is never replaced, or the saved data could not be opened.
                byte[] plain = ProtectedData.Unprotect(File.ReadAllBytes(path), null, DataProtectionScope.CurrentUser);
                return Encoding.UTF8.GetString(plain);
            }
            byte[] bytes = new byte[32];
            using (RandomNumberGenerator random = RandomNumberGenerator.Create()) random.GetBytes(bytes);
            string key = Convert.ToBase64String(bytes).Replace('+', '-').Replace('/', '_');
            Directory.CreateDirectory(folder);
            string temporary = path + ".tmp";
            File.WriteAllBytes(temporary, ProtectedData.Protect(Encoding.UTF8.GetBytes(key), null, DataProtectionScope.CurrentUser));
            File.Move(temporary, path);
            return key;
        }
    }

    class Controller
    {
        public readonly string AppFolder = AppDomain.CurrentDomain.BaseDirectory;
        public readonly string State = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Retis Terminal");
        public string VaultKeyValue = "";
        /// This launch's name: the controller cancels a start of this launch that reaches it after this launch's stop.
        public readonly string Session = Guid.NewGuid().ToString("N");

        public Dictionary<string, object> Run(params string[] arguments)
        {
            ProcessStartInfo info = new ProcessStartInfo(Path.Combine(AppFolder, "python", "RetisRuntime.exe"));
            StringBuilder line = new StringBuilder("-I \"" + Path.Combine(AppFolder, "kit", "retis_desktop.py") + "\"");
            foreach (string argument in arguments) line.Append(" " + argument);
            info.Arguments = line.ToString();
            info.UseShellExecute = false;
            // No console window for the controller, and none for the Terminal it starts: they share this hidden console.
            info.CreateNoWindow = true;
            info.RedirectStandardOutput = true;
            info.RedirectStandardError = true;
            info.StandardOutputEncoding = Encoding.UTF8;
            info.WorkingDirectory = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            foreach (string name in new[] { "PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP" }) info.EnvironmentVariables.Remove(name);
            info.EnvironmentVariables["ATTAS_TERMINAL_VAULT_KEY"] = VaultKeyValue;
            info.EnvironmentVariables["RETIS_DESKTOP_SESSION"] = Session;
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            Directory.CreateDirectory(State);
            string errors = Path.Combine(State, "desktop-stderr.log");
            try
            {
                using (Process process = Process.Start(info))
                {
                    process.ErrorDataReceived += (sender, e) => { if (e.Data != null) { try { File.AppendAllText(errors, e.Data + Environment.NewLine); } catch (IOException) { } } };
                    process.BeginErrorReadLine();
                    string output = process.StandardOutput.ReadToEnd();
                    process.WaitForExit();
                    string[] lines = output.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries);
                    JavaScriptSerializer json = new JavaScriptSerializer();
                    for (int i = lines.Length - 1; i >= 0; i--)
                    {
                        try { return json.Deserialize<Dictionary<string, object>>(lines[i].Trim()); }
                        catch (ArgumentException) { }
                        catch (InvalidOperationException) { }
                    }
                    return Failure("The Terminal controller stopped with code " + process.ExitCode + ".");
                }
            }
            catch (Exception error) { return Failure(error.Message); }
        }

        static Dictionary<string, object> Failure(string message)
        {
            Dictionary<string, object> value = new Dictionary<string, object>();
            value["error"] = message;
            return value;
        }
    }

    class TrayApp : ApplicationContext
    {
        const int CheckEvery = 3600 * 1000;  // hourly; the controller reads the feed at most every 12 hours
        const int StopAttempts = 5;  // each waits up to two minutes for a start in progress
        /// One tray app runs per Windows session; the installer asks it to quit through this event (--quit-for-update).
        const string SingleName = "Local\\RetisTerminalTray";
        const string QuitEventName = "Local\\RetisTerminalTrayQuit";
        /// Opening the app again asks the running one to show its Terminal window.
        const string OpenEventName = "Local\\RetisTerminalTrayOpen";
        const int QuitWait = 150 * 1000;  // its own Quit: the Terminal's stop, and the person's answer if that fails
        EventWaitHandle quitRequests, openRequests;
        /// The Terminal's windows in this app.
        readonly TerminalWindows windows;
        /// A developer's run against a Terminal already running here: it starts, stops and reads nothing (DevTerminal).
        readonly string devAddress;
        readonly Controller controller = new Controller();
        readonly NotifyIcon icon = new NotifyIcon();
        readonly ContextMenuStrip menu = new ContextMenuStrip();
        readonly ToolStripMenuItem statusLine = new ToolStripMenuItem();
        readonly ToolStripMenuItem updateLine = new ToolStripMenuItem();
        /// The menu's lines, kept so they follow the Terminal's language each time the menu opens (A3).
        readonly ToolStripMenuItem openItem = new ToolStripMenuItem();
        readonly ToolStripMenuItem browserItem = new ToolStripMenuItem();
        readonly ToolStripMenuItem updateItem = new ToolStripMenuItem();
        readonly ToolStripMenuItem quitItem = new ToolStripMenuItem();
        Func<string> status = () => "";
        string latest;
        /// The first New version window waits until the Terminal has a language, so it doesn't cover the language box
        /// in another language (A2); 30 minutes at most, then it shows anyway.
        readonly System.Windows.Forms.Timer languageWatch = new System.Windows.Forms.Timer { Interval = 5000 };
        int languageWaited;
        bool languageWaitOver;
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        readonly Control invoker = new Control();
        readonly string version;
        string download;
        /// Where the Terminal is: opening it again while it starts joins that start, and Quit stops what it starts.
        enum Phase { Idle, Starting, Running, Stopping }
        Phase phase = Phase.Idle;
        bool openWhenStarted;
        /// Start and stop run on one worker, one after another, in the order asked: Quit never overtakes a start.
        readonly BlockingCollection<Action> lifecycle = new BlockingCollection<Action>();
        /// Set by Quit: a start still queued is skipped, so nothing starts the Terminal after the app has gone.
        volatile bool startsCancelled;

        public TrayApp(string devAddress)
        {
            this.devAddress = devAddress;
            invoker.CreateControl();
            // A developer's run keeps its windows' places and storage apart from the app's own.
            windows = new TerminalWindows(devAddress != null ? Path.Combine(controller.State, "dev-windows") : controller.State);
            windows.Fallback = Browse;
            Thread worker = new Thread(() => { foreach (Action work in lifecycle.GetConsumingEnumerable()) work(); });
            worker.IsBackground = true;
            worker.Start();
            version = ReadVersion();
            statusLine.Enabled = false;
            updateLine.Visible = false;
            updateLine.Click += (s, e) => OpenDownload();
            menu.Items.Add(statusLine);
            menu.Items.Add(updateLine);
            menu.Items.Add(new ToolStripSeparator());
            openItem.Click += (s, e) => OpenTerminal();
            openItem.Font = new Font(openItem.Font, FontStyle.Bold);
            menu.Items.Add(openItem);
            browserItem.Click += (s, e) => OpenInBrowser();
            menu.Items.Add(browserItem);
            // A launcher, plus a check for a new Retis Terminal now rather than at the daily check. Everything else
            // (problem reports, components and their updates) is a Phema in the Terminal.
            updateItem.Click += (s, e) => CheckUpdate(true);
            menu.Items.Add(updateItem);
            menu.Items.Add(new ToolStripSeparator());
            quitItem.Click += (s, e) => Quit();
            menu.Items.Add(quitItem);
            Relabel();
            // The Terminal's language may have changed since: the menu reads it as it opens.
            menu.Opening += (s, e) => { Words.Refresh(); Relabel(); };
            string iconPath = Path.Combine(controller.AppFolder, "RetisTerminal.ico");
            icon.Icon = File.Exists(iconPath) ? new Icon(iconPath) : SystemIcons.Application;
            icon.Text = "Retis Terminal";
            icon.ContextMenuStrip = menu;
            icon.DoubleClick += (s, e) => OpenTerminal();
            icon.Visible = true;
            // Opening the app again (its Start menu entry, or the installer's Open now) shows the Terminal's window.
            openRequests = new EventWaitHandle(false, EventResetMode.AutoReset, OpenEventName);
            Thread opener = new Thread(() => { while (openRequests.WaitOne()) invoker.BeginInvoke((Action)OpenTerminal); });
            opener.IsBackground = true;
            opener.Start();
            if (devAddress != null)
            {
                // A developer's run: Quit (and --quit-for-update) closes the windows and the app, and nothing else.
                SetStatus(() => Words.T("執行中", "正在运行", "Running"));
                phase = Phase.Running;
                quitRequests = new EventWaitHandle(false, EventResetMode.AutoReset, QuitEventName);
                Thread devQuit = new Thread(() =>
                {
                    while (quitRequests.WaitOne())
                    {
                        windows.Record("quit-asked", "handle", invoker.IsHandleCreated);
                        try { invoker.BeginInvoke((Action)Quit); }
                        catch (Exception error) { windows.Record("quit-failed", "message", error.Message); }
                    }
                });
                devQuit.IsBackground = true;
                devQuit.Start();
                windows.Open(devAddress);
                return;
            }
            try { controller.VaultKeyValue = VaultKey.Load(controller.State); }
            catch (Exception error)
            {
                Show(Words.T("無法讀取保護您資料的金鑰。請用安裝 Retis Terminal 的同一個 Windows 帳號開啟。",
                             "无法读取保护您数据的密钥。请使用安装 Retis Terminal 的同一个 Windows 账户打开。",
                             "It couldn't read the key that protects your data. Open Retis Terminal with the Windows account that installed it.")
                     + Environment.NewLine + error.Message, MessageBoxIcon.Error);
                icon.Visible = false;
                Environment.Exit(1);
            }
            // An installer about to replace this app asks it to quit (--quit-for-update): the same Quit as the menu's.
            quitRequests = new EventWaitHandle(false, EventResetMode.AutoReset, QuitEventName);
            Thread listener = new Thread(() => { while (quitRequests.WaitOne()) invoker.BeginInvoke((Action)Quit); });
            listener.IsBackground = true;
            listener.Start();
            // The MAS Manager starts at login from now on (per user, no admin rights; nothing changes once set up).
            Background(new[] { "install-login" }, result => { });
            Start(true);
            languageWatch.Tick += (s, e) =>
            {
                Words.Refresh();
                if (!Words.Chosen && ++languageWaited < 360) return;
                languageWatch.Stop();
                languageWaitOver = !Words.Chosen;
                CheckUpdate(false);
            };
            timer.Interval = CheckEvery;
            timer.Tick += (s, e) => CheckUpdate(false);
            timer.Start();
            System.Windows.Forms.Timer first = new System.Windows.Forms.Timer();
            first.Interval = 20000;
            first.Tick += (s, e) => { first.Stop(); CheckUpdate(false); };
            first.Start();
        }

        string ReadVersion()
        {
            string path = Path.Combine(controller.AppFolder, "kit", "package-manifest.json");
            try
            {
                Dictionary<string, object> manifest = new JavaScriptSerializer() { MaxJsonLength = 64 * 1024 * 1024 }
                    .Deserialize<Dictionary<string, object>>(File.ReadAllText(path));
                return manifest.ContainsKey("version") ? Convert.ToString(manifest["version"]) : "";
            }
            catch (Exception) { return ""; }
        }

        /// Queue start or stop on the lifecycle worker and hand its result back on the UI thread.
        void Lifecycle(string command, Action<Dictionary<string, object>> done)
        {
            lifecycle.Add(() =>
            {
                Dictionary<string, object> result;
                if (command == "start" && startsCancelled)
                {
                    result = new Dictionary<string, object>();
                    result["error"] = "Retis Terminal is quitting.";
                    result["cancelled"] = true;
                }
                else result = controller.Run(command);
                invoker.BeginInvoke(new Action(() => done(result)));
            });
        }

        /// Run any other controller command on a worker thread and hand its result back on the UI thread.
        void Background(string[] arguments, Action<Dictionary<string, object>> done)
        {
            ThreadPool.QueueUserWorkItem(_ =>
            {
                Dictionary<string, object> result = controller.Run(arguments);
                invoker.BeginInvoke(new Action(() => done(result)));
            });
        }

        static string Text(Dictionary<string, object> value, string key)
        {
            object found;
            return value.TryGetValue(key, out found) && found != null ? Convert.ToString(found) : null;
        }

        static bool Flag(Dictionary<string, object> value, string key)
        {
            object found;
            return value.TryGetValue(key, out found) && found is bool && (bool)found;
        }

        /// The status line keeps its words, not their text, so it follows the Terminal's language.
        void SetStatus(Func<string> state)
        {
            status = state;
            statusLine.Text = "Retis Terminal " + version + " — " + state();
            string tip = "Retis Terminal — " + state();
            icon.Text = tip.Length > 63 ? tip.Substring(0, 63) : tip;
        }

        /// Every line of the menu in the language the tray speaks now.
        void Relabel()
        {
            openItem.Text = Words.T("開啟", "打开", "Open");
            browserItem.Text = Words.T("在瀏覽器開啟", "在浏览器打开", "Open in Browser");
            updateItem.Text = Words.T("檢查更新", "检查更新", "Check for Updates");
            quitItem.Text = Words.T("結束", "退出", "Quit");
            SetStatus(status);
            if (latest != null) updateLine.Text = Words.T("有新版本 " + latest + " → 下載", "有新版本 " + latest + " → 下载", "New version " + latest + " → Download");
        }

        void Start(bool openAfter)
        {
            openWhenStarted = openWhenStarted || openAfter;
            if (phase != Phase.Idle)
            {
                // A start in progress opens the Terminal when it is done; its starting window comes forward meanwhile.
                if (openAfter && phase == Phase.Starting) windows.ShowStarting();
                return;
            }
            phase = Phase.Starting;
            SetStatus(() => Words.T("啟動中…", "正在启动…", "Starting…"));
            // The Terminal's window opens at once and counts the seconds until the Terminal answers (#720).
            if (openWhenStarted) windows.ShowStarting();
            Lifecycle("start", result =>
            {
                if (phase != Phase.Starting) return;  // Quit meanwhile: its stop handles the rest.
                bool open = openWhenStarted;
                openWhenStarted = false;
                string address = Text(result, "open");
                if (address != null)
                {
                    phase = Phase.Running;
                    SetStatus(() => Words.T("執行中", "正在运行", "Running"));
                    if (open) windows.Open(address);
                    return;
                }
                phase = Phase.Idle;
                SetStatus(() => Words.T("無法啟動", "无法启动", "Not running"));
                windows.CloseStarting();
                DialogResult answer = Answer(owner => MessageBox.Show(owner,
                    (Text(result, "error") ?? "") + Environment.NewLine + Environment.NewLine +
                    Words.T("要再試一次嗎？選「否」會改為儲存一份問題報告。", "要再试一次吗？选择“否”会改为保存一份问题报告。", "Try again? Choose No to save a problem report instead."),
                    Words.T("Retis Terminal 無法啟動", "Retis Terminal 无法启动", "Retis Terminal couldn't start"), MessageBoxButtons.YesNoCancel, MessageBoxIcon.Warning));
                // The Terminal isn't running, so Retis MAS Manager's Problem report can't be opened: the app saves its own.
                if (answer == DialogResult.Yes) Start(true);
                else if (answer == DialogResult.No) SaveReport();
            });
        }

        void OpenTerminal()
        {
            if (devAddress != null) { windows.Open(devAddress); return; }
            if (phase != Phase.Running) { Start(true); return; }
            Background(new[] { "address" }, result =>
            {
                if (phase != Phase.Running) return;
                string address = Text(result, "open");
                if (address != null) windows.Open(address);
                else { phase = Phase.Idle; Start(true); }  // It stopped since; start it again.
            });
        }

        /// The Terminal in the default browser instead, as before the app had windows of its own.
        void OpenInBrowser()
        {
            if (devAddress != null) { Browse(devAddress); return; }
            if (phase != Phase.Running) { Start(false); return; }
            Background(new[] { "address" }, result =>
            {
                string address = Text(result, "open");
                if (phase == Phase.Running && address != null) Browse(address);
            });
        }

        void SaveReport()
        {
            Background(new[] { "report" }, result =>
            {
                string path = Text(result, "report");
                if (path == null) { Show(Text(result, "error") ?? "", MessageBoxIcon.Warning); return; }
                Process.Start("explorer.exe", "/select,\"" + path + "\"");
                Show(Words.T("已儲存問題報告：", "已保存问题报告：", "Problem report saved: ") + Path.GetFileName(path) + Environment.NewLine +
                     Words.T("報告不含密碼與金鑰，附加到問題回報前請先看過內容。", "报告不含密码和密钥，附加到问题反馈前请先查看内容。", "It has no passwords or keys; please look it over before attaching it."),
                     MessageBoxIcon.Information);
            });
        }

        void CheckUpdate(bool force)
        {
            // Asked from the menu, it says it is checking, with the seconds, until the answer shows (#901).
            SavingPanel checking = force ? new SavingPanel(WindowWords.Checking) : null;
            Background(force ? new[] { "check-update", "--force" } : new[] { "check-update" }, result =>
            {
                if (checking != null) checking.Close();
                Words.Refresh();
                string error = Text(result, "error");
                if (error != null)
                {
                    // The controller's reason is in English and already in its log: say it in the app's language.
                    if (force) Show(Words.T("現在無法檢查更新。請確認網路連線，稍後再試一次。",
                                            "现在无法检查更新。请确认网络连接，稍后再试一次。",
                                            "Can't check for updates right now. Check your network and try again later."), MessageBoxIcon.Warning);
                    return;
                }
                string latest = Text(result, "latest");
                if (!Flag(result, "updateAvailable") || latest == null)
                {
                    updateLine.Visible = false;
                    if (force) Show(Words.T("Retis Terminal " + version + " 是最新版本。", "Retis Terminal " + version + " 已是最新版本。", "Retis Terminal " + version + " is the latest version."), MessageBoxIcon.Information);
                    return;
                }
                download = Text(result, "download");
                this.latest = latest;
                updateLine.Text = Words.T("有新版本 " + latest + " → 下載", "有新版本 " + latest + " → 下载", "New version " + latest + " → Download");
                updateLine.Visible = true;
                if (!force && !Words.Chosen && !languageWaitOver)
                {
                    languageWatch.Start();  // the menu's New version line is already there
                    return;
                }
                bool required = Flag(result, "required");
                string seenPath = Path.Combine(controller.State, "announced-version.txt");
                string seen = File.Exists(seenPath) ? File.ReadAllText(seenPath).Trim() : "";
                if (force || required || seen != latest)
                {
                    try { File.WriteAllText(seenPath, latest); } catch (IOException) { }
                    string message = required
                        ? Words.T("這個版本已不再支援，請下載 " + latest + "。", "此版本已不再受支持，请下载 " + latest + "。", "This version is no longer supported. Please download " + latest + ".")
                        : Words.T("Retis Terminal " + latest + " 已推出（您使用的是 " + version + "）。",
                                  "Retis Terminal " + latest + " 已发布（您使用的是 " + version + "）。",
                                  "Retis Terminal " + latest + " is available (you have " + version + ").");
                    string notes = InLanguage(Part(result, "notes"));
                    if (notes != null) message += Environment.NewLine + Environment.NewLine + notes;
                    message += Environment.NewLine + Environment.NewLine +
                        Words.T("按「下載」取得安裝檔，下載後執行它即可。安裝程式會先結束 Retis Terminal，您的資料和登入都會保留。按「稍後」只關閉這個視窗，之後可從系統匣圖示的選單下載。",
                                "点击“下载”获取安装程序，下载后运行即可。安装程序会先退出 Retis Terminal，您的数据和登录都会保留。点击“稍后”只关闭此窗口，之后可从系统托盘图标的菜单下载。",
                                "Download gets the installer; run it once it has downloaded. It quits Retis Terminal first, and your data and sign-in stay. Later only closes this window; the tray icon's menu still offers the download.") +
                        Environment.NewLine +
                        Words.T("若 Windows 顯示「Windows 已保護您的電腦」，請按「其他資訊」→「仍要執行」。",
                                "如果 Windows 显示“Windows 已保护你的电脑”，请点击“更多信息”→“仍要运行”。",
                                "If Windows says \"Windows protected your PC\", choose More info → Run anyway.") +
                        Environment.NewLine +
                        Words.T("如果瀏覽器詢問是否保留這個檔案，或下載一直停在「未確認」，請選「保留」。",
                                "如果浏览器询问是否保留此文件，或下载一直停在“未确认”，请选择“保留”。",
                                "If your browser asks whether to keep the file, or the download stays “Unconfirmed”, choose Keep.");
                    if (AskToDownload(message, InLanguage(Part(result, "guide"))) == DialogResult.Yes)
                        OpenDownload();
                }
            });
        }

        /// The New version window: what changed, what Download does and how to install, with a link to the install
        /// guide. A message box can't hold a link, so this is a small form with Download and Later.
        static DialogResult AskToDownload(string message, string guide)
        {
            using (Form form = new Form())
            {
                form.Text = Words.T("有新版本", "有新版本", "New version");
                form.Font = SystemFonts.MessageBoxFont;
                form.FormBorderStyle = FormBorderStyle.FixedDialog;
                form.MaximizeBox = false;
                form.MinimizeBox = false;
                form.ShowIcon = false;
                // A tray app can't take the foreground, so the window stays above the others (Chrome once hid a
                // message box) and asks for the focus once it shows.
                form.TopMost = true;
                form.Shown += (s, e) => form.Activate();
                form.StartPosition = FormStartPosition.CenterScreen;
                form.AutoSize = true;
                form.AutoSizeMode = AutoSizeMode.GrowAndShrink;
                // The panel keeps the margin: a form's own padding doesn't move a child placed at its corner.
                FlowLayoutPanel layout = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(16) };
                layout.Controls.Add(new Label { Text = message, AutoSize = true, MaximumSize = new Size(460, 0), Margin = new Padding(0, 0, 0, 10) });
                if (guide != null && guide.StartsWith("https://", StringComparison.Ordinal))
                {
                    LinkLabel link = new LinkLabel { Text = Words.T("安裝說明", "安装说明", "How to install"), AutoSize = true, Margin = new Padding(0, 0, 0, 14) };
                    link.LinkClicked += (s, e) => Browse(guide);
                    layout.Controls.Add(link);
                }
                Button download = new Button { Text = Words.T("下載", "下载", "Download"), DialogResult = DialogResult.Yes, AutoSize = true, MinimumSize = new Size(88, 0) };
                Button later = new Button { Text = Words.T("稍後", "稍后", "Later"), DialogResult = DialogResult.No, AutoSize = true, MinimumSize = new Size(88, 0) };
                FlowLayoutPanel buttons = new FlowLayoutPanel { FlowDirection = FlowDirection.RightToLeft, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Anchor = AnchorStyles.Right, Margin = new Padding(0) };
                buttons.Controls.Add(later);  // right to left: Later at the right edge, Download beside it
                buttons.Controls.Add(download);
                layout.Controls.Add(buttons);
                form.Controls.Add(layout);
                form.AcceptButton = download;
                form.CancelButton = later;
                return form.ShowDialog();
            }
        }

        /// One of the feed's {language: text} values in the app's language, else English; null when it has none.
        static string InLanguage(Dictionary<string, object> texts)
        {
            if (texts == null) return null;
            string en = Text(texts, "en");
            string chosen = Words.T(Text(texts, "zh-Hant") ?? en, Text(texts, "zh-Hans") ?? en, en);
            return string.IsNullOrEmpty(chosen) ? null : chosen;
        }

        static Dictionary<string, object> Part(Dictionary<string, object> value, string key)
        {
            object found;
            return value.TryGetValue(key, out found) ? found as Dictionary<string, object> : null;
        }

        void OpenDownload()
        {
            if (!string.IsNullOrEmpty(download) && download.StartsWith("https://", StringComparison.Ordinal)) Browse(download);
        }

        static void Browse(string address)
        {
            // The browser downloads updates itself; nothing installs silently.
            Process.Start(new ProcessStartInfo(address) { UseShellExecute = true });
        }

        static void Show(string text, MessageBoxIcon kind)
        {
            Answer(owner => MessageBox.Show(owner, text, "Retis Terminal", MessageBoxButtons.OK, kind));
        }

        /// A message box above the other windows, with a taskbar button: a tray app's own box has no owner and opened
        /// behind them, so a click on the menu seemed to do nothing (#901). Its owner is a hidden window on top, as the
        /// New version window stays on top.
        static DialogResult Answer(Func<IWin32Window, DialogResult> ask)
        {
            using (Form owner = new Form { ShowInTaskbar = false, Opacity = 0, TopMost = true, FormBorderStyle = FormBorderStyle.None,
                                           StartPosition = FormStartPosition.CenterScreen, Size = new Size(1, 1) })
            {
                owner.Show();
                owner.Activate();
                return ask(owner);
            }
        }

        /// Quit: the pages are asked first what is unsaved (Save, Don't Save or Cancel), and Cancel keeps everything
        /// running. An installer replacing the app asks the same; the person may keep it running.
        void Quit()
        {
            if (phase == Phase.Stopping) return;
            windows.Record("quit", "windows", windows.HasWindows);
            if (windows.HasWindows)
            {
                windows.ConfirmClose(null, true, go =>
                {
                    if (!go) return;
                    windows.CloseAll();
                    QuitNow();
                });
                return;
            }
            QuitNow();
        }

        void QuitNow()
        {
            if (phase == Phase.Stopping) return;
            if (devAddress != null) { Finish(); return; }
            SetStatus(() => Words.T("正在結束…", "正在退出…", "Stopping…"));
            timer.Stop();
            if (phase == Phase.Idle) { Finish(); return; }
            // Quit while starting stops too: the stop runs after the start in progress, and a start still queued is skipped.
            phase = Phase.Stopping;
            startsCancelled = true;
            Stop(1);
        }

        /// A start that is still running answers busy; it stops its own Terminal when it is done, and the stop is asked
        /// again. Only a confirmed stop quits; any other answer says the Terminal may still be running and offers to try
        /// again or quit anyway.
        void Stop(int attempt)
        {
            Lifecycle("stop", result =>
            {
                if (Flag(result, "stopped")) { Finish(); return; }
                if (Flag(result, "busy") && attempt < StopAttempts) { Stop(attempt + 1); return; }
                StopFailed(Text(result, "error") ?? "");
            });
        }

        void StopFailed(string detail)
        {
            SetStatus(() => Words.T("無法結束", "无法退出", "Couldn't stop"));
            string advice = Words.T("Retis Terminal 可能仍在執行。要再試一次嗎？選「否」就直接結束。",
                                    "Retis Terminal 可能仍在运行。要再试一次吗？选择“否”就直接退出。",
                                    "Retis Terminal may still be running. Try again? Choose No to quit anyway.");
            DialogResult answer = Answer(owner => MessageBox.Show(owner,
                detail.Length == 0 ? advice : detail + Environment.NewLine + Environment.NewLine + advice,
                Words.T("Retis Terminal 無法結束", "Retis Terminal 无法退出", "Retis Terminal couldn't stop"), MessageBoxButtons.YesNo, MessageBoxIcon.Warning));
            if (answer == DialogResult.Yes)
            {
                SetStatus(() => Words.T("正在結束…", "正在退出…", "Stopping…"));
                Stop(1);
            }
            else Finish();
        }

        void Finish()
        {
            icon.Visible = false;
            icon.Dispose();
            ExitThread();
        }

        /// RetisTerminal.exe --quit-for-update, run by the installer from its own copy before it replaces the app: asks a
        /// running tray app to quit as its Quit does, and waits for it. Answers 0 when none runs any more, 1 when it is
        /// still running after the wait, and 2 for a tray app from before this one, which can't be asked (the installer
        /// then stops it as before).
        static int QuitForUpdate()
        {
            EventWaitHandle quit;
            if (!EventWaitHandle.TryOpenExisting(QuitEventName, out quit))
            {
                Mutex running;
                if (!Mutex.TryOpenExisting(SingleName, out running)) return 0;
                running.Dispose();
                return 2;
            }
            using (quit) quit.Set();
            using (Mutex single = new Mutex(false, SingleName))
            {
                bool owned;
                try { owned = single.WaitOne(QuitWait); }
                catch (AbandonedMutexException) { owned = true; }
                if (!owned) return 1;
                single.ReleaseMutex();
                return 0;
            }
        }

        [STAThread]
        static void Main(string[] args)
        {
            if (Array.IndexOf(args, "--quit-for-update") >= 0)
            {
                Environment.ExitCode = QuitForUpdate();
                return;
            }
            // A developer's run (--terminal-url) may speak another language than Windows' (--ui-language zh-TW), as the
            // Mac app's tests pass -AppleLanguages: its questions are checked and pictured in each language.
            int language = Array.IndexOf(args, "--ui-language");
            if (DevTerminal.Address(args) != null && language >= 0 && language + 1 < args.Length)
            {
                CultureInfo culture = CultureInfo.GetCultureInfo(args[language + 1]);
                CultureInfo.DefaultThreadCurrentUICulture = culture;
                Thread.CurrentThread.CurrentUICulture = culture;
                Words.Fixed = true;
            }
            bool first;
            using (Mutex single = new Mutex(true, SingleName, out first))
            {
                if (!first)
                {
                    // Opening the app again opens the Terminal again: in the running app's window, or, for a running
                    // app from before it had windows, in the browser.
                    EventWaitHandle showIt;
                    if (EventWaitHandle.TryOpenExisting(OpenEventName, out showIt)) { using (showIt) showIt.Set(); return; }
                    Controller other = new Controller();
                    try { other.VaultKeyValue = VaultKey.Load(other.State); } catch (Exception) { return; }
                    string address = Text(other.Run("address"), "open");
                    if (address != null) Browse(address);
                    return;
                }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new TrayApp(DevTerminal.Address(args)));
                // Free at once, so an installer waiting for this app to quit goes on.
                single.ReleaseMutex();
            }
        }
    }
}
