// Retis Terminal for Windows: the Terminal in windows of this app, as the Mac app shows it (floating layout P7).
//
// The Mac app (packaging/desktop/mac/RetisTerminal.swift) shows the Terminal page in a window of its own and, in Separate
// windows, each Phema's Retis Window as a native window with no caption or address bar, on any screen. This is the same
// on Windows (Alvin, 2026-12-22: "build windows and phema as the same ui of mac app"), with Microsoft's WebView2 in
// place of WebKit. The pages stay the Terminal's own; this app only gives them windows and the same small retisHost
// (version 2, kind 'windows'): the screens and this window's place, and messages to place it, bring it forward, make the
// Terminal window the toolbar, say where its bar is, and answer before a window closes or the app quits.
//
// Windows' own ways stay: the window buttons sit at the right (the page draws them on its own bar where the Mac's three
// are native), Ctrl instead of Cmd, and the questions' buttons in Windows' order (Save, Don't Save, Cancel).
//
// Written for the C# 5 compiler that ships with .NET Framework 4.8, with Microsoft.Web.WebView2 (pinned in
// config/releases/desktop-webview2.json) beside the program:
//   csc /target:winexe /platform:x64 ... /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll
//       /out:RetisTerminal.exe RetisTerminal.cs RetisWindows.cs
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Retis
{
    /// The words of the windows, the questions and the page's dialogs, in the tray's language (Words.T): read each time,
    /// so they follow the Terminal's language when it changes (A3).
    static class WindowWords
    {
        public static string Ok { get { return Words.T("確定", "确定", "OK"); } }
        public static string Cancel { get { return Words.T("取消", "取消", "Cancel"); } }
        public static string Save { get { return Words.T("儲存", "保存", "Save"); } }
        public static string DontSave { get { return Words.T("不儲存", "不保存", "Don't Save"); } }
        public static string TryAgain { get { return Words.T("再試一次", "再试一次", "Try Again"); } }
        public static string Show { get { return Words.T("顯示", "显示", "Show"); } }
        public static string Close { get { return Words.T("關閉", "关闭", "Close"); } }
        public static string SaveBeforeClosing { get { return Words.T("關閉前要儲存變更嗎？", "关闭前要保存更改吗？", "Save changes before closing?"); } }
        public static string SaveBeforeQuitting { get { return Words.T("結束前要儲存變更嗎？", "退出前要保存更改吗？", "Save changes before quitting?"); } }
        public static string NotSavedTitle { get { return Words.T("有些變更無法儲存", "有些更改无法保存", "Some changes couldn't be saved"); } }
        public static string OpenToSave { get { return Words.T("請開啟它再儲存", "请打开它再保存", "open it to save"); } }
        public static string Workspace { get { return Words.T("工作區", "工作区", "Workspace"); } }
        public static string StillSaving { get { return Words.T("仍在儲存", "仍在保存", "still saving"); } }
        public static string NotApplied { get { return Words.T("變更尚未套用", "更改尚未应用", "changes not applied"); } }
        public static string Dialog { get { return Words.T("對話框", "对话框", "Dialog"); } }
        public static string CloseThese { get { return Words.T("要關閉這些 Phema 嗎？", "要关闭这些 Phema 吗？", "Close these Phemas?"); } }
        public static string ClosingRemoves { get { return Words.T("關閉會移除它保存的內容：", "关闭会移除它保存的内容：", "Closing removes what it keeps:"); } }
        public static string GoesToRecent { get { return Words.T("它會移到「最近關閉」，7 天內可原樣重新開啟。", "它会移到“最近关闭”，7 天内可原样重新打开。",
                                                             "It goes to Recently closed, where you can reopen it as it was for 7 days."); } }
        public static string LeavePage { get { return Words.T("要離開這個頁面嗎？您所做的變更可能不會儲存。", "要离开此页面吗？您所做的更改可能不会保存。",
                                                          "Leave this page? Changes you made may not be saved."); } }
        public static string Leave { get { return Words.T("離開", "离开", "Leave"); } }
        public static string Stay { get { return Words.T("留下", "留下", "Stay"); } }
        public static string Downloaded { get { return Words.T("已下載到「下載」資料夾：", "已下载到“下载”文件夹：", "Downloaded to Downloads: "); } }
        public static string NoWebView { get { return Words.T(
            "這台電腦缺少 Microsoft Edge WebView2 執行階段，Retis Terminal 改在瀏覽器中開啟。可從 Microsoft 網站安裝 WebView2 後再開啟。",
            "这台电脑缺少 Microsoft Edge WebView2 运行时，Retis Terminal 改在浏览器中打开。可从 Microsoft 网站安装 WebView2 后再打开。",
            "This PC has no Microsoft Edge WebView2 Runtime, so Retis Terminal opens in the browser instead. Install WebView2 from Microsoft's site, then open it again."); } }
        /// The starting page's two lines (#720); {0} is where its script counts the seconds.
        public static string StartingSeconds { get { return Words.T("正在啟動 Retis Terminal… {0} 秒", "正在启动 Retis Terminal… {0} 秒", "Starting Retis Terminal… {0} s"); } }
        public static string FirstStart { get { return Words.T("安裝或更新後第一次啟動，可能需要約一分鐘。", "安装或更新后第一次启动，可能需要约一分钟。",
                                                           "The first start after installing or updating can take about a minute."); } }
        public static string ClosePhema(string name) { return Words.T("要關閉 " + name + " 嗎？", "要关闭 " + name + " 吗？", "Close " + name + "?"); }
        public static string Saving(int seconds) { return Words.T("儲存中… " + seconds + " 秒", "保存中… " + seconds + " 秒", "Saving… " + seconds + " s"); }
        public static string Checking(int seconds) { return Words.T("正在檢查更新… " + seconds + " 秒", "正在检查更新… " + seconds + " 秒", "Checking for updates… " + seconds + " s"); }
        public static string CouldntSave(string reason)
        {
            return string.IsNullOrEmpty(reason) ? Words.T("無法儲存", "无法保存", "couldn't save")
                : Words.T("無法儲存：" + reason, "无法保存：" + reason, "couldn't save: " + reason);
        }
    }

    /// One piece of unsaved work a page reported (Terminal web/unsaved-work.js), as the Mac app reads it. Kind `keeps` is
    /// apart: what a view keeps in its window, which closing that window removes; nothing saves it.
    class Unsaved
    {
        public string Id, Kind, Label, What, State;
        public bool CanSave;
        public HostForm Window;

        static string Flat(Dictionary<string, object> row, string key, int limit)
        {
            object raw;
            string text = row.TryGetValue(key, out raw) && raw is string ? (string)raw : "";
            StringBuilder flat = new StringBuilder();
            foreach (char c in text) flat.Append(char.IsControl(c) ? ' ' : c);
            string done = flat.ToString().Trim();
            return done.Length > limit ? done.Substring(0, limit) : done;
        }

        public static Unsaved From(object value, HostForm window)
        {
            Dictionary<string, object> row = value as Dictionary<string, object>;
            if (row == null) return null;
            object id, kind, canSave;
            if (!row.TryGetValue("id", out id) || !(id is string) || ((string)id).Length == 0 || ((string)id).Length > 200) return null;
            if (!row.TryGetValue("kind", out kind) || Array.IndexOf(new[] { "view", "dialog", "workspace", "keeps" }, kind as string) < 0) return null;
            Unsaved item = new Unsaved { Id = (string)id, Kind = (string)kind, Window = window };
            item.Label = Flat(row, "label", 120);
            item.What = Flat(row, "what", 200);
            item.State = Flat(row, "state", 20);
            item.CanSave = item.Kind != "keeps" && row.TryGetValue("canSave", out canSave) && canSave is bool && (bool)canSave;
            return item;
        }

        /// One line of the question; `reason` when its save just failed.
        public string Line(string reason)
        {
            string line;
            if (Kind == "workspace") line = WindowWords.Workspace + " — " + (State == "saving" ? WindowWords.StillSaving : WindowWords.CouldntSave(What));
            else if (Kind == "dialog") line = (Label.Length == 0 ? WindowWords.Dialog : Label) + " — " + WindowWords.NotApplied;
            else line = (Label.Length == 0 ? "Phema" : Label) + (What.Length == 0 ? "" : " — " + What);
            if (Kind == "keeps") return line;
            if (reason != null) line += " (" + WindowWords.CouldntSave(reason) + ")";
            else if (!CanSave) line += " (" + WindowWords.OpenToSave + ")";
            return line;
        }
    }

    static class Native
    {
        public const int WM_NCCALCSIZE = 0x83, WM_NCHITTEST = 0x84, WM_SYSCOMMAND = 0x112, WM_NCLBUTTONDBLCLK = 0xA3;
        public const int SC_MAXIMIZE = 0xF030, SC_DRAGMOVE = 0xF012;
        public const int SWP_FRAMECHANGED = 0x20, SWP_NOMOVE = 0x2, SWP_NOSIZE = 0x1, SWP_NOZORDER = 0x4, SWP_NOACTIVATE = 0x10;
        [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, int flags);
        [DllImport("user32.dll")] public static extern int SetWindowRgn(IntPtr hWnd, IntPtr region, bool redraw);
        [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
        [DllImport("user32.dll")] public static extern bool ReleaseCapture();
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern int GetSystemMetricsForDpi(int index, uint dpi);
        [DllImport("gdi32.dll")] public static extern IntPtr CreateRectRgn(int l, int t, int r, int b);
        [DllImport("gdi32.dll")] public static extern IntPtr CreateRoundRectRgn(int l, int t, int r, int b, int w, int h);
        [DllImport("gdi32.dll")] public static extern int CombineRgn(IntPtr dest, IntPtr a, IntPtr b, int mode);
        [DllImport("gdi32.dll")] public static extern bool DeleteObject(IntPtr obj);
        [DllImport("shcore.dll")] public static extern int GetDpiForMonitor(IntPtr monitor, int type, out uint x, out uint y);
        [DllImport("user32.dll")] public static extern IntPtr MonitorFromPoint(Point pt, uint flags);
        [DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(IntPtr hWnd, int attribute, ref int value, int size);
        public const int RGN_OR = 2;

        /// A screen's scale: its own DPI over 96 (per-monitor, as the manifest asks).
        public static double Scale(Screen screen)
        {
            try
            {
                uint x, y;
                IntPtr monitor = MonitorFromPoint(new Point(screen.Bounds.Left + 1, screen.Bounds.Top + 1), 2);
                if (GetDpiForMonitor(monitor, 0, out x, out y) == 0 && x > 0) return x / 96.0;
            }
            catch (Exception) { }
            return 1.0;
        }
    }

    /// The Terminal's screens in the page's coordinates: CSS pixels, each screen at its own scale, from the top left of the
    /// main screen, as Chrome's Window Management API gives them, so the page treats both alike.
    static class Screens
    {
        class Place { public Screen Screen; public double Scale; public double Left, Top; }

        static List<Place> All()
        {
            List<Place> places = new List<Place>();
            Screen primary = Screen.PrimaryScreen;
            foreach (Screen s in Screen.AllScreens)
            {
                double scale = Native.Scale(s);
                // Each screen's own size in its own scale, placed where it sits beside the main screen.
                places.Add(new Place { Screen = s, Scale = scale, Left = (s.Bounds.Left - primary.Bounds.Left) / scale, Top = (s.Bounds.Top - primary.Bounds.Top) / scale });
            }
            return places;
        }

        static Place Of(Rectangle physical)
        {
            Screen screen = Screen.FromRectangle(physical);
            foreach (Place p in All()) if (p.Screen.DeviceName == screen.DeviceName) return p;
            return All()[0];
        }

        public static Dictionary<string, object> Record(Screen s)
        {
            Place p = null;
            foreach (Place each in All()) if (each.Screen.DeviceName == s.DeviceName) p = each;
            if (p == null) p = All()[0];
            Rectangle b = s.Bounds, w = s.WorkingArea;
            Dictionary<string, object> record = new Dictionary<string, object>();
            // Windows' own name for the screen (DISPLAY1), as Chrome's Window Management API names screens by their device.
            string label = (s.DeviceName ?? "").TrimStart('\\', '.').Trim();
            record["label"] = label.Length > 0 ? label : "DISPLAY" + (Array.IndexOf(Screen.AllScreens, s) + 1);
            record["left"] = p.Left; record["top"] = p.Top; record["width"] = b.Width / p.Scale; record["height"] = b.Height / p.Scale;
            record["availLeft"] = p.Left + (w.Left - b.Left) / p.Scale; record["availTop"] = p.Top + (w.Top - b.Top) / p.Scale;
            record["availWidth"] = w.Width / p.Scale; record["availHeight"] = w.Height / p.Scale;
            record["isPrimary"] = s.Primary; record["devicePixelRatio"] = p.Scale;
            return record;
        }

        public static List<object> Records()
        {
            List<object> list = new List<object>();
            foreach (Screen s in Screen.AllScreens) list.Add(Record(s));
            return list;
        }

        /// A window's frame in the page's coordinates, and back.
        public static Dictionary<string, object> PageRect(Rectangle physical)
        {
            Place p = Of(physical);
            Rectangle b = p.Screen.Bounds;
            Dictionary<string, object> rect = new Dictionary<string, object>();
            rect["x"] = p.Left + (physical.Left - b.Left) / p.Scale; rect["y"] = p.Top + (physical.Top - b.Top) / p.Scale;
            rect["width"] = physical.Width / p.Scale; rect["height"] = physical.Height / p.Scale;
            return rect;
        }

        public static Rectangle Physical(double x, double y, double width, double height)
        {
            Place chosen = null;
            foreach (Place p in All())
            {
                Rectangle b = p.Screen.Bounds;
                if (x >= p.Left && y >= p.Top && x < p.Left + b.Width / p.Scale && y < p.Top + b.Height / p.Scale) { chosen = p; break; }
            }
            if (chosen == null) chosen = All()[0];
            Rectangle s = chosen.Screen.Bounds;
            return new Rectangle((int)Math.Round(s.Left + (x - chosen.Left) * chosen.Scale), (int)Math.Round(s.Top + (y - chosen.Top) * chosen.Scale),
                                 (int)Math.Round(width * chosen.Scale), (int)Math.Round(height * chosen.Scale));
        }

        /// A frame kept on a screen there is: one off every screen moves onto the main screen.
        public static Rectangle OnScreen(Rectangle rect)
        {
            Rectangle inner = Rectangle.Inflate(rect, -40, -20);
            foreach (Screen s in Screen.AllScreens) if (s.WorkingArea.IntersectsWith(inner)) return rect;
            Rectangle w = Screen.PrimaryScreen.WorkingArea;
            int width = Math.Min(rect.Width, w.Width), height = Math.Min(rect.Height, w.Height);
            return new Rectangle(w.Left + (w.Width - width) / 2, w.Top + (w.Height - height) / 2, width, height);
        }
    }

    /// A window of the Terminal: the Terminal page's (the Retis Terminal toolbar in Separate windows), a Phema's Retis
    /// Window, or another Terminal page (Settings in a window of their own keep the caption).
    class HostForm : Form
    {
        public enum Roles { Terminal, Retis, Page }
        readonly Roles role;
        public Roles Role { get { return role; } }
        public readonly WebView2 Web = new WebView2();
        /// The page draws its own bar where the caption was: the Retis Window always, the Terminal window as the toolbar.
        bool frameless;
        /// The Terminal window's toolbar state in Separate windows: off, on (floating, small), grown (a dialog is open).
        public string ToolbarMode = "off";
        public Rectangle? BeforeGrow { get; set; }
        /// The page's own close question was answered: the next close goes ahead.
        public bool CloseAnswered;
        /// What the page shows of the toolbar (CSS pixels): the strip, and any menu or dialog it opened.
        public List<RectangleF> Shape = new List<RectangleF>();

        public HostForm(Roles role)
        {
            this.role = role;
            Text = "Retis Terminal";
            StartPosition = FormStartPosition.Manual;
            BackColor = Color.FromArgb(0x10, 0x15, 0x1c);
            string iconPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "RetisTerminal.ico");
            if (File.Exists(iconPath)) Icon = new Icon(iconPath);
            Web.Dock = DockStyle.Fill;
            Web.DefaultBackgroundColor = BackColor;
            Controls.Add(Web);
            MinimumSize = role == Roles.Terminal ? new Size(420, 48) : new Size(320, 200);
            if (role == Roles.Retis) frameless = true;
        }

        public double DpiScale { get { return DeviceDpi / 96.0; } }

        public void SetFrameless(bool value)
        {
            if (frameless == value) return;
            frameless = value;
            if (IsHandleCreated) Native.SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0,
                Native.SWP_FRAMECHANGED | Native.SWP_NOMOVE | Native.SWP_NOSIZE | Native.SWP_NOZORDER | Native.SWP_NOACTIVATE);
        }

        public bool Frameless { get { return frameless; } }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            // Windows 11 rounds a window's corners as the Mac does (DWMWA_WINDOW_CORNER_PREFERENCE, round).
            int round = 2;
            try { Native.DwmSetWindowAttribute(Handle, 33, ref round, 4); } catch (Exception) { }
            if (frameless) Native.SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0,
                Native.SWP_FRAMECHANGED | Native.SWP_NOMOVE | Native.SWP_NOSIZE | Native.SWP_NOZORDER | Native.SWP_NOACTIVATE);
        }

        protected override void WndProc(ref Message m)
        {
            // A frameless window keeps Windows' resizing borders and shadow but no caption: the page's bar is its caption
            // (CSS app-region, which WebView2 hands to Windows, so dragging, snapping and double-click work as on a caption).
            if (m.Msg == Native.WM_NCCALCSIZE && m.WParam != IntPtr.Zero && frameless)
            {
                Native.RECT before = (Native.RECT)Marshal.PtrToStructure(m.LParam, typeof(Native.RECT));
                base.WndProc(ref m);
                Native.RECT after = (Native.RECT)Marshal.PtrToStructure(m.LParam, typeof(Native.RECT));
                // A maximized window reaches past the screen by its border: its top stays below the screen's edge.
                after.Top = before.Top + (WindowState == FormWindowState.Maximized ? Native.GetSystemMetricsForDpi(33, (uint)DeviceDpi) + Native.GetSystemMetricsForDpi(92, (uint)DeviceDpi) : 0);
                Marshal.StructureToPtr(after, m.LParam, false);
                m.Result = IntPtr.Zero;
                return;
            }
            // The toolbar stays a strip: it never maximizes.
            if (Role == Roles.Terminal && ToolbarMode != "off")
            {
                if (m.Msg == Native.WM_SYSCOMMAND && (m.WParam.ToInt64() & 0xFFF0) == Native.SC_MAXIMIZE) return;
                if (m.Msg == Native.WM_NCLBUTTONDBLCLK) return;
            }
            base.WndProc(ref m);
        }

        /// The toolbar's window shows only what its page draws there: the strip, and a menu or dialog it opens below.
        public void ApplyShape()
        {
            if (!IsHandleCreated) return;
            if (Role != Roles.Terminal || ToolbarMode == "off" || Shape.Count == 0) { Native.SetWindowRgn(Handle, IntPtr.Zero, true); return; }
            double scale = DpiScale;
            IntPtr region = Native.CreateRectRgn(0, 0, 0, 0);
            bool first = true;
            foreach (RectangleF r in Shape)
            {
                int l = (int)Math.Floor(r.Left * scale), t = (int)Math.Floor(r.Top * scale), w = (int)Math.Ceiling(r.Right * scale), b = (int)Math.Ceiling(r.Bottom * scale);
                if (w <= l || b <= t) continue;
                int corner = (int)Math.Round((first ? 20 : 16) * scale);
                IntPtr part = Native.CreateRoundRectRgn(l, t, w + 1, b + 1, corner, corner);
                Native.CombineRgn(region, region, part, Native.RGN_OR);
                Native.DeleteObject(part);
                first = false;
            }
            // Windows owns the region from here on.
            Native.SetWindowRgn(Handle, region, true);
        }
    }

    /// The Terminal's windows in this app. One WebView2 environment holds the Terminal's storage for all of them, in the
    /// app's own folder.
    class TerminalWindows
    {
        HostForm terminal;
        readonly List<HostForm> others = new List<HostForm>();
        Uri origin;
        CoreWebView2Environment environment;
        readonly string state;
        readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };
        /// Developer runs only: each host event as a JSON line (RETIS_HOST_TRACE).
        readonly string trace;
        /// Developer runs only: answers for the close questions, in order (save, cancel, discard, show, close).
        readonly Queue<string> scriptedAnswers = new Queue<string>();
        /// Developer runs only: a folder for pictures of each window and each question (RETIS_HOST_PICTURES).
        readonly string pictures;
        bool asking;
        int nextAsk;
        readonly Dictionary<string, Action<object>> answers = new Dictionary<string, Action<object>>();
        readonly Timer pictureWatch = new Timer();
        /// Called when the first window opens and after the last one closes.
        public Action<bool> Shown = delegate { };
        /// The Terminal's address could not be shown here (no WebView2): the tray opens it in the browser.
        public Action<string> Fallback = delegate { };

        public TerminalWindows(string stateFolder)
        {
            state = stateFolder;
            trace = Environment.GetEnvironmentVariable("RETIS_HOST_TRACE") ?? "";
            if (trace.Length > 0)
            {
                File.WriteAllText(trace, "");
                foreach (string answer in (Environment.GetEnvironmentVariable("RETIS_HOST_ANSWERS") ?? "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
                    scriptedAnswers.Enqueue(answer.Trim());
                pictures = Environment.GetEnvironmentVariable("RETIS_HOST_PICTURES");
                if (!string.IsNullOrEmpty(pictures))
                {
                    // A test asks for pictures of every window by leaving a file named `snap` in the folder.
                    pictureWatch.Interval = 400;
                    pictureWatch.Tick += (s, e) => TakePicturesIfAsked();
                    pictureWatch.Start();
                }
            }
            Microsoft.Win32.SystemEvents.DisplaySettingsChanged += (s, e) => ScreensChanged();
        }

        List<HostForm> All
        {
            get
            {
                List<HostForm> all = new List<HostForm>();
                if (terminal != null) all.Add(terminal);
                all.AddRange(others);
                return all;
            }
        }

        public bool HasWindows { get { return All.Count > 0; } }

        // ── Opening ─────────────────────────────────────────────────────────────────────────────────────────────────

        /// Show the Terminal at this address: its window comes forward when it is open, else opens and loads it. The
        /// starting window (ShowStarting) loads it in place.
        public async void Open(string address)
        {
            HostForm waiting = starting;
            Task waitingReady = startingReady;
            starting = null;
            startingReady = null;
            if (waiting != null && (waiting.IsDisposed || waiting != terminal)) waiting = null;
            if (waiting == null && terminal != null && !terminal.IsDisposed)
            {
                Raise(terminal);
                return;
            }
            Uri url = new Uri(address);
            origin = new Uri(url.GetLeftPart(UriPartial.Authority) + "/");
            HostForm window = waiting ?? MakeWindow(HostForm.Roles.Terminal, SavedFrame("terminal") ?? DefaultTerminalFrame());
            terminal = window;
            try
            {
                if (waiting == null) await Prepare(window, true);
                else
                {
                    // Prepared without the retisHost, which names the Terminal's origin: known only now.
                    await waitingReady;
                    await window.Web.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(HostScript());
                }
            }
            catch (Exception error)
            {
                // No WebView2 Runtime (Windows 10 without Edge's runtime): the Terminal opens in the browser, as before.
                Record("nowebview", "message", error.Message);
                if (terminal == window) terminal = null;
                window.CloseAnswered = true;
                window.Close();
                MessageBox.Show(WindowWords.NoWebView, "Retis Terminal", MessageBoxButtons.OK, MessageBoxIcon.Information);
                Fallback(address);
                return;
            }
            if (window.IsDisposed) return;
            window.CloseAnswered = false;  // the Terminal's page answers for its unsaved work from now on
            window.Web.CoreWebView2.Navigate(address);
            ShowWindow(window);
            Record("opened", "role", "terminal");
        }

        /// The Terminal window while the Terminal starts (#720): it opens at once with a page that counts the seconds,
        /// instead of the browser's "can't reach this site" page or nothing for a minute, and Open loads the Terminal in
        /// it once the Terminal answers. Nothing of the Terminal's is in it yet, so closing it asks nothing.
        HostForm starting;
        Task startingReady;

        public async void ShowStarting()
        {
            if (terminal != null && !terminal.IsDisposed)
            {
                Raise(terminal);
                return;
            }
            HostForm window = MakeWindow(HostForm.Roles.Terminal, SavedFrame("terminal") ?? DefaultTerminalFrame());
            window.CloseAnswered = true;
            terminal = window;
            starting = window;
            Task ready = Prepare(window, false);
            startingReady = ready;
            try
            {
                await ready;
            }
            catch (Exception error)
            {
                // No WebView2 Runtime: Open says so and opens the browser once the Terminal answers.
                Record("nowebview", "message", error.Message);
                if (starting == window) { starting = null; startingReady = null; }
                if (terminal == window) terminal = null;
                window.Close();
                return;
            }
            if (window.IsDisposed || starting != window) return;  // the Terminal answered first, or the start failed
            window.Web.CoreWebView2.NavigateToString(StartingPage());
            ShowWindow(window);
            Record("starting");
        }

        /// The start failed: the starting window goes before the tray says why.
        public void CloseStarting()
        {
            HostForm window = starting;
            starting = null;
            startingReady = null;
            if (window == null || window.IsDisposed) return;
            window.CloseAnswered = true;
            window.Close();
            if (terminal == window) terminal = null;
        }

        /// The starting page, the same as the Mac app's (RetisTerminal.swift startingTemplate): its two lines in the
        /// tray's language, dark or light as Windows is, and one script that counts the seconds since it opened.
        const string StartingTemplate = @"<!DOCTYPE html>
<html lang='%LANG%'>
<head>
<meta charset='utf-8'>
<meta name='color-scheme' content='dark light'>
<title>Retis Terminal</title>
<style>
html,body{height:100%;margin:0}
body{display:flex;align-items:center;justify-content:center;background:#10151c;color:#e7ecf2;font:15px/1.5 'Segoe UI','Microsoft JhengHei UI','Microsoft YaHei UI','PingFang TC',-apple-system,system-ui,sans-serif}
main{display:flex;flex-direction:column;align-items:center;gap:10px;padding:24px;text-align:center}
.spinner{width:28px;height:28px;box-sizing:border-box;border-radius:50%;border:3px solid rgba(231,236,242,.16);border-top-color:#e0b577;animation:spin 1s linear infinite}
h1{margin:6px 0 0;font-size:17px;font-weight:600}
p{margin:0;color:#8a98aa;font-size:13px}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-color-scheme: light){body{background:#f6f7f9;color:#24394b}.spinner{border-color:rgba(36,57,75,.14);border-top-color:#87541b}p{color:#50697e}}
@media (prefers-reduced-motion: reduce){.spinner{animation:none}}
</style>
</head>
<body>
<main>
<div class='spinner' aria-hidden='true'></div>
<h1>%BEFORE%<span id='seconds'>0</span>%AFTER%</h1>
<p>%NOTE%</p>
</main>
<script>
const began = Date.now(), seconds = document.getElementById('seconds');
setInterval(() => { seconds.textContent = String(Math.floor((Date.now() - began) / 1000)); }, 1000);
</script>
</body>
</html>
";

        static string StartingPage()
        {
            string[] line = WindowWords.StartingSeconds.Split(new[] { "{0}" }, 2, StringSplitOptions.None);
            return StartingTemplate.Replace("%LANG%", Words.Current)
                .Replace("%BEFORE%", WebUtility.HtmlEncode(line[0]))
                .Replace("%AFTER%", WebUtility.HtmlEncode(line.Length > 1 ? line[1] : ""))
                .Replace("%NOTE%", WebUtility.HtmlEncode(WindowWords.FirstStart));
        }

        /// The Terminal's windows close; the Terminal page reopens its Phemas' windows next time (decision 3). Only after
        /// the person answered about unsaved work (ConfirmClose).
        public void CloseAll()
        {
            foreach (HostForm window in All) { window.CloseAnswered = true; window.Close(); }
        }

        async Task<CoreWebView2Environment> Environment2()
        {
            if (environment != null) return environment;
            CoreWebView2EnvironmentOptions options = new CoreWebView2EnvironmentOptions();
            // The Terminal's calls ask for the microphone and camera only on its own card; no autoplay block for its sounds.
            options.AdditionalBrowserArguments = "--autoplay-policy=no-user-gesture-required";
            environment = await CoreWebView2Environment.CreateAsync(null, Path.Combine(state, "webview2"), options);
            return environment;
        }

        HostForm MakeWindow(HostForm.Roles role, Rectangle frame)
        {
            HostForm window = new HostForm(role);
            window.Bounds = frame;
            window.FormClosing += (s, e) => Closing(window, e);
            window.FormClosed += (s, e) => Closed(window);
            window.Move += (s, e) => Moved(window);
            window.Resize += (s, e) => Moved(window);
            window.DpiChanged += (s, e) => { Moved(window); window.ApplyShape(); };
            return window;
        }

        /// The window's WebView2: settings as the Mac app's WKWebView has them, and this app's retisHost (not yet in the
        /// starting window, before the Terminal's origin is known: Open adds it).
        async Task Prepare(HostForm window, bool withHost)
        {
            CoreWebView2Environment env = await Environment2();
            await window.Web.EnsureCoreWebView2Async(env);
            CoreWebView2 core = window.Web.CoreWebView2;
            CoreWebView2Settings settings = core.Settings;
            bool developer = trace.Length > 0;
            settings.AreDevToolsEnabled = developer;
            settings.AreBrowserAcceleratorKeysEnabled = developer;  // no reload, find or print keys: the Terminal's own
            settings.IsStatusBarEnabled = false;
            settings.IsZoomControlEnabled = false;
            settings.AreDefaultScriptDialogsEnabled = false;
            settings.IsGeneralAutofillEnabled = false;
            settings.IsPasswordAutosaveEnabled = false;
            settings.IsNonClientRegionSupportEnabled = true;  // the page's bar (CSS app-region) is the window's caption
            settings.UserAgent = settings.UserAgent + " RetisTerminal";
            if (withHost) await core.AddScriptToExecuteOnDocumentCreatedAsync(HostScript());
            core.WebMessageReceived += (s, e) => Received(window, e);
            core.NewWindowRequested += (s, e) => NewWindow(window, e);
            // The page closes its own window (a Retis Window whose Phema went back to the canvas): no question, as on the Mac.
            core.WindowCloseRequested += (s, e) => { window.CloseAnswered = true; window.Close(); };
            core.DocumentTitleChanged += (s, e) =>
            {
                string title = core.DocumentTitle;
                window.Text = string.IsNullOrEmpty(title) || title.StartsWith("127.0.0.1", StringComparison.Ordinal) ? "Retis Terminal" : title;
            };
            core.NavigationStarting += (s, e) => Navigating(e);
            core.NavigationCompleted += (s, e) => Record("loaded", "role", window.Role.ToString().ToLowerInvariant(), "ok", e.IsSuccess, "address", core.Source.Split('#')[0]);
            // A window the page opens (window.open) gets its first page before the script above applies to it: WebView2
            // runs document-created scripts in the popup's blank first document only. A Terminal page that comes up
            // without its retisHost is loaded once more, which runs the script, and keeps its name and opener.
            bool reloaded = false;
            core.DOMContentLoaded += async (s, e) =>
            {
                if (reloaded || window.Role == HostForm.Roles.Terminal || !IsTerminal(core.Source)) return;
                try
                {
                    string has = await core.ExecuteScriptAsync("!!window.retisHost");
                    if (has == "true") return;
                    reloaded = true;
                    Record("reload", "role", window.Role.ToString().ToLowerInvariant());
                    core.Reload();
                }
                catch (Exception) { }
            };
            core.DownloadStarting += (s, e) => Download(e);
            core.PermissionRequested += (s, e) => Permission(core, e, true);
            core.FrameCreated += (s, e) => { e.Frame.PermissionRequested += (fs, fe) => { fe.State = CoreWebView2PermissionState.Deny; fe.Handled = true; Record("media", "granted", false); }; };
            core.ScriptDialogOpening += (s, e) => PageDialog(window, e);
            core.ContextMenuRequested += (s, e) => ContextMenu(e);
            core.ProcessFailed += (s, e) => { try { core.Reload(); } catch (Exception) { } };
        }

        // ── retisHost ───────────────────────────────────────────────────────────────────────────────────────────────

        /// The page's retisHost, the same as the Mac app's: the screens and this window's place, and messages to place it,
        /// bring it forward, make the Terminal window the toolbar, and say where its bar is. Version 2 answers the close
        /// questions. Windows adds what the page needs to draw the window's own buttons (minimize, zoom, close) and the
        /// toolbar's shape. Only the Terminal's own pages get it, in their main frame.
        string HostScript()
        {
            string errors = trace.Length == 0 ? "" :
                "addEventListener('error', e => post({type: 'error', message: String(e.message || e)}));" +
                "addEventListener('unhandledrejection', e => post({type: 'error', message: String(e.reason && e.reason.message || e.reason)}));";
            return "(() => {" +
                "if (window !== window.top || window.retisHost || !window.chrome || !window.chrome.webview) return;" +
                "if (location.origin !== " + json.Serialize(origin.GetLeftPart(UriPartial.Authority)) + ") return;" +
                "const post = message => { try { window.chrome.webview.postMessage(message); } catch (e) {} };" +
                "const copy = value => value == null ? null : JSON.parse(JSON.stringify(value));" +
                "const listeners = new Set();" +
                "let screens = " + json.Serialize(Screens.Records()) + ", screen = null, frame = null, closer = null, maximized = false;" +
                "const host = Object.freeze({" +
                "  kind: 'windows', version: 2," +
                "  get screens() { return copy(screens) || []; }," +
                "  get screen() { return copy(screen); }," +
                "  get frame() { return copy(frame); }," +
                "  get maximized() { return maximized; }," +
                "  place(rect) { post({type: 'place', rect: copy(rect)}); }," +
                "  raise() { post({type: 'raise'}); }," +
                "  toolbar(mode, height) { post({type: 'toolbar', mode: String(mode), height: Number(height) || 0}); }," +
                "  regions(value) { post({type: 'regions', drag: copy(value && value.drag) || [], noDrag: copy(value && value.noDrag) || [], soft: copy(value && value.soft) || [], names: copy(value && value.names) || []}); }," +
                "  shape(rects) { post({type: 'shape', rects: copy(rects) || []}); }," +
                "  minimize() { post({type: 'minimize'}); }," +
                "  zoom() { post({type: 'zoom'}); }," +
                "  close() { post({type: 'close'}); }," +
                "  drag() { post({type: 'drag'}); }," +
                "  on(listener) { if (typeof listener === 'function') listeners.add(listener); return () => listeners.delete(listener); }," +
                "  closing(fn) { closer = typeof fn === 'function' ? fn : null; }," +
                "});" +
                "Object.defineProperty(window, 'retisHost', {value: host});" +
                "window.chrome.webview.addEventListener('message', async message => {" +
                "  const event = message.data;" +
                "  if (!event || typeof event !== 'object') return;" +
                "  if (event.type === 'ask') {" +
                "    let value = null; try { value = closer ? copy(await closer(copy(event.request))) : null; } catch (e) { value = null; }" +
                "    post({type: 'answer', id: event.id, value}); return;" +
                "  }" +
                "  if (event.screens) screens = event.screens;" +
                "  if (event.screen) screen = event.screen;" +
                "  if (event.frame) frame = event.frame;" +
                "  if (typeof event.maximized === 'boolean') maximized = event.maximized;" +
                "  for (const listener of [...listeners]) { try { listener(copy(event)); } catch (e) { setTimeout(() => { throw e; }); } }" +
                "});" +
                errors +
                "post({type: 'hello'});" +
                "})();";
        }

        void Send(HostForm window, Dictionary<string, object> message)
        {
            try { if (window.Web.CoreWebView2 != null) window.Web.CoreWebView2.PostWebMessageAsJson(json.Serialize(message)); }
            catch (Exception) { }
        }

        Dictionary<string, object> Place(HostForm window)
        {
            Dictionary<string, object> place = new Dictionary<string, object>();
            place["type"] = "frame";
            Rectangle bounds = window.WindowState == FormWindowState.Normal ? window.Bounds : window.RestoreBounds;
            place["frame"] = Screens.PageRect(window.WindowState == FormWindowState.Maximized ? window.Bounds : bounds);
            place["screen"] = Screens.Record(Screen.FromControl(window));
            place["maximized"] = window.WindowState == FormWindowState.Maximized;
            return place;
        }

        void ScreensChanged()
        {
            List<object> screens = Screens.Records();
            foreach (HostForm window in All)
            {
                Dictionary<string, object> message = new Dictionary<string, object>();
                message["type"] = "screens"; message["screens"] = screens;
                Send(window, message);
                Send(window, Place(window));
            }
            Record("screens", "count", screens.Count);
        }

        bool IsTerminal(string address)
        {
            Uri url;
            if (origin == null || !Uri.TryCreate(address, UriKind.Absolute, out url)) return false;
            return url.Scheme == origin.Scheme && url.Host == origin.Host && url.Port == origin.Port;
        }

        void Received(HostForm window, CoreWebView2WebMessageReceivedEventArgs e)
        {
            if (!IsTerminal(e.Source)) { Record("refused", "role", window.Role.ToString().ToLowerInvariant(), "source", e.Source); return; }
            Dictionary<string, object> body;
            try { body = json.DeserializeObject(e.WebMessageAsJson) as Dictionary<string, object>; }
            catch (Exception) { return; }
            if (body == null) return;
            string type = Str(body, "type");
            switch (type)
            {
                case "hello":
                    {
                        Record("hello", "role", window.Role.ToString().ToLowerInvariant());
                        Dictionary<string, object> hello = Place(window);
                        hello["type"] = "hello";
                        hello["screens"] = Screens.Records();
                        Send(window, hello);
                        break;
                    }
                case "place":
                    {
                        Dictionary<string, object> rect = body.ContainsKey("rect") ? body["rect"] as Dictionary<string, object> : null;
                        Rectangle? frame = FrameFrom(rect);
                        if (frame == null) return;
                        if (window.WindowState != FormWindowState.Normal) window.WindowState = FormWindowState.Normal;
                        window.Bounds = frame.Value;
                        Record("placed", "role", window.Role.ToString().ToLowerInvariant(), "frame", Screens.PageRect(window.Bounds));
                        break;
                    }
                case "raise":
                    Raise(window);
                    Record("raised", "role", window.Role.ToString().ToLowerInvariant());
                    break;
                case "toolbar":
                    {
                        string mode = Str(body, "mode");
                        if (window.Role != HostForm.Roles.Terminal || Array.IndexOf(new[] { "off", "on", "grown" }, mode) < 0) return;
                        SetToolbar(window, mode, Num(body, "height"));
                        break;
                    }
                case "regions":
                    // WebView2 takes the page's bar from its CSS (app-region); the rectangles are kept for the trace only.
                    if (trace.Length > 0) Record("regions", "role", window.Role.ToString().ToLowerInvariant(), "drag", Count(body, "drag"), "noDrag", Count(body, "noDrag"));
                    break;
                case "shape":
                    {
                        List<RectangleF> rects = new List<RectangleF>();
                        object list;
                        if (body.TryGetValue("rects", out list) && list is IEnumerable)
                            foreach (object item in (IEnumerable)list)
                            {
                                object[] v = item as object[];
                                if (v == null && item is ArrayList) v = ((ArrayList)item).ToArray();
                                if (v == null || v.Length != 4 || rects.Count >= 40) continue;
                                try { rects.Add(new RectangleF(Convert.ToSingle(v[0]), Convert.ToSingle(v[1]), Math.Max(0, Convert.ToSingle(v[2])), Math.Max(0, Convert.ToSingle(v[3])))); }
                                catch (Exception) { }
                            }
                        window.Shape = rects;
                        window.ApplyShape();
                        Record("shape", "rects", rects.Count, "mode", window.ToolbarMode);
                        break;
                    }
                case "minimize":
                    window.WindowState = FormWindowState.Minimized;
                    break;
                case "zoom":
                    if (window.Role == HostForm.Roles.Terminal && window.ToolbarMode != "off") return;
                    window.WindowState = window.WindowState == FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
                    break;
                case "close":
                    window.Close();
                    break;
                case "drag":
                    // The Phema's name on the bar: a press that moves drags the window (Mac: soft rects).
                    if (window.WindowState == FormWindowState.Maximized) return;
                    Native.ReleaseCapture();
                    Native.PostMessage(window.Handle, Native.WM_SYSCOMMAND, (IntPtr)(Native.SC_DRAGMOVE), IntPtr.Zero);
                    break;
                case "answer":
                    {
                        string id = Str(body, "id");
                        Action<object> done;
                        if (id != null && answers.TryGetValue(id, out done)) { answers.Remove(id); done(body.ContainsKey("value") ? body["value"] : null); }
                        break;
                    }
                case "error":
                    Record("pageError", "role", window.Role.ToString().ToLowerInvariant(), "message", Str(body, "message") ?? "");
                    break;
            }
        }

        static string Str(Dictionary<string, object> body, string key)
        {
            object value;
            return body.TryGetValue(key, out value) ? value as string : null;
        }

        static double Num(Dictionary<string, object> body, string key)
        {
            object value;
            if (!body.TryGetValue(key, out value) || value == null) return 0;
            try { double d = Convert.ToDouble(value, CultureInfo.InvariantCulture); return double.IsNaN(d) || double.IsInfinity(d) ? 0 : d; }
            catch (Exception) { return 0; }
        }

        static int Count(Dictionary<string, object> body, string key)
        {
            object value;
            return body.TryGetValue(key, out value) && value is ICollection ? ((ICollection)value).Count : 0;
        }

        /// A place the page asked for, kept to a sensible size and on a screen there is.
        static Rectangle? FrameFrom(Dictionary<string, object> rect)
        {
            if (rect == null) return null;
            foreach (string key in new[] { "x", "y", "width", "height" }) if (!rect.ContainsKey(key)) return null;
            double x = Num(rect, "x"), y = Num(rect, "y"), width = Math.Min(Math.Max(Num(rect, "width"), 240), 20000), height = Math.Min(Math.Max(Num(rect, "height"), 48), 20000);
            return Screens.OnScreen(Screens.Physical(x, y, width, height));
        }

        void Raise(HostForm window)
        {
            if (window.WindowState == FormWindowState.Minimized) window.WindowState = FormWindowState.Normal;
            if (!window.Visible) window.Show();
            window.Activate();
            Native.SetForegroundWindow(window.Handle);
        }

        void ShowWindow(HostForm window)
        {
            bool first = true;
            foreach (HostForm other in All) if (other != window && other.Visible) first = false;
            if (first) Shown(true);
            window.Show();
            window.Activate();
        }

        // ── The toolbar ─────────────────────────────────────────────────────────────────────────────────────────────

        /// Separate windows: the Terminal window becomes the Retis Terminal toolbar, a strip above other windows with no
        /// caption, 60 points high. It shows only what its page draws there (the strip, and a menu or dialog it opens below
        /// it, as a menu-bar menu: the window's shape). One window: it is the Terminal window again, where it was.
        void SetToolbar(HostForm window, string mode, double height)
        {
            string was = window.ToolbarMode;
            if (mode == was && mode != "grown") return;
            int strip = (int)Math.Round(60 * window.DpiScale);
            if (was == "off")
            {
                SaveFrame(window.WindowState == FormWindowState.Normal ? window.Bounds : window.RestoreBounds, "terminal");
                window.WindowState = FormWindowState.Normal;
                window.SetFrameless(true);
                window.TopMost = true;
                Rectangle bar = SavedFrame("toolbar") ?? DefaultToolbarFrame(Screen.FromControl(window));
                bar = new Rectangle(bar.Left, bar.Top, bar.Width, strip);
                window.MinimumSize = new Size((int)(420 * window.DpiScale), strip);
                window.MaximumSize = new Size(int.MaxValue / 2, strip);
                window.Bounds = Screens.OnScreen(bar);
            }
            window.ToolbarMode = mode;
            if (mode == "grown")
            {
                if (was != "grown") window.BeforeGrow = window.Bounds;
                Rectangle before = window.BeforeGrow ?? window.Bounds;
                Rectangle visible = Screen.FromControl(window).WorkingArea;
                int tall = (int)Math.Min(Math.Max(strip, (height > 0 ? height : 760) * window.DpiScale), visible.Height - 20 * window.DpiScale);
                window.MaximumSize = Size.Empty;
                window.Bounds = new Rectangle(before.Left, before.Top, before.Width, tall);
            }
            else if (was == "grown" && window.BeforeGrow != null)
            {
                window.Bounds = window.BeforeGrow.Value;
                window.BeforeGrow = null;
                window.MaximumSize = new Size(int.MaxValue / 2, strip);
            }
            if (mode == "off")
            {
                if (was == "grown" && window.BeforeGrow != null) window.Bounds = window.BeforeGrow.Value;
                window.BeforeGrow = null;
                SaveFrame(window.Bounds, "toolbar");
                window.TopMost = false;
                window.Shape = new List<RectangleF>();
                window.SetFrameless(false);
                window.MinimumSize = new Size(420, 48);
                window.MaximumSize = Size.Empty;
                window.Bounds = SavedFrame("terminal") ?? DefaultTerminalFrame();
            }
            window.ApplyShape();
            Record("toolbar", "mode", mode, "frame", Screens.PageRect(window.Bounds));
        }

        static Rectangle DefaultTerminalFrame()
        {
            Rectangle visible = Screen.PrimaryScreen.WorkingArea;
            double scale = Native.Scale(Screen.PrimaryScreen);
            int width = (int)Math.Min(1280 * scale, visible.Width - 80 * scale), height = (int)Math.Min(860 * scale, visible.Height - 80 * scale);
            return new Rectangle(visible.Left + (visible.Width - width) / 2, visible.Top + (visible.Height - height) / 2, width, height);
        }

        static Rectangle DefaultToolbarFrame(Screen screen)
        {
            Rectangle visible = screen.WorkingArea;
            double scale = Native.Scale(screen);
            int width = (int)Math.Min(1280 * scale, visible.Width - 40 * scale);  // every toolbar button keeps its word
            return new Rectangle(visible.Left + (int)(20 * scale), visible.Top, width, (int)(60 * scale));
        }

        /// The windows' places, kept in the app's own folder (the Mac app keeps them in its defaults).
        Rectangle? SavedFrame(string key)
        {
            try
            {
                string[] parts = File.ReadAllText(Path.Combine(state, "window-" + key + ".txt")).Split(',');
                if (parts.Length != 4) return null;
                Rectangle rect = new Rectangle(int.Parse(parts[0], CultureInfo.InvariantCulture), int.Parse(parts[1], CultureInfo.InvariantCulture),
                                               int.Parse(parts[2], CultureInfo.InvariantCulture), int.Parse(parts[3], CultureInfo.InvariantCulture));
                return rect.Width >= 200 && rect.Height >= 40 ? Screens.OnScreen(rect) : (Rectangle?)null;
            }
            catch (Exception) { return null; }
        }

        void SaveFrame(Rectangle rect, string key)
        {
            try
            {
                Directory.CreateDirectory(state);
                File.WriteAllText(Path.Combine(state, "window-" + key + ".txt"), string.Join(",", rect.Left, rect.Top, rect.Width, rect.Height));
            }
            catch (Exception) { }
        }

        // ── Windows the pages open ──────────────────────────────────────────────────────────────────────────────────

        async void NewWindow(HostForm from, CoreWebView2NewWindowRequestedEventArgs e)
        {
            string address = e.Uri ?? "";
            bool blank = address.Length == 0 || address == "about:blank";
            if (!blank && !IsTerminal(address))
            {
                OpenOutside(address);
                e.Handled = true;
                return;
            }
            CoreWebView2Deferral deferral = e.GetDeferral();
            try
            {
                Uri url;
                Uri.TryCreate(address, UriKind.Absolute, out url);
                // A Phema's Retis Window draws its own bar; Settings in a window of their own (panel=...) keep the caption.
                bool panel = url != null && (url.Query.Contains("panel=") || url.Query.Contains("&panel"));
                HostForm.Roles role = url != null && url.AbsolutePath.EndsWith("/phema-window.html", StringComparison.Ordinal) && !panel
                    ? HostForm.Roles.Retis : HostForm.Roles.Page;
                CoreWebView2WindowFeatures features = e.WindowFeatures;
                double width = features.HasSize ? features.Width : 900, height = features.HasSize ? features.Height : 640;
                Rectangle frame;
                if (features.HasPosition) frame = Screens.Physical(features.Left, features.Top, width, height);
                else
                {
                    Rectangle at = from.Bounds;
                    frame = new Rectangle(at.Left + (int)(40 * from.DpiScale), at.Top + (int)(40 * from.DpiScale), (int)(width * from.DpiScale), (int)(height * from.DpiScale));
                }
                frame = BelowToolbar(Screens.OnScreen(frame));
                HostForm window = MakeWindow(role, frame);
                others.Add(window);
                await Prepare(window, true);
                e.NewWindow = window.Web.CoreWebView2;
                e.Handled = true;
                ShowWindow(window);
                Record("opened", "role", role.ToString().ToLowerInvariant(), "path", url != null ? url.AbsolutePath : "", "frame", Screens.PageRect(window.Bounds));
            }
            catch (Exception error) { Record("openFailed", "message", error.Message); }
            finally { deferral.Complete(); }
        }

        /// A new window that would sit under the floating toolbar strip opens just below it, so its bar stays in reach.
        Rectangle BelowToolbar(Rectangle frame)
        {
            if (terminal == null || terminal.ToolbarMode == "off" || !frame.IntersectsWith(terminal.Bounds)) return frame;
            Rectangle visible = Screen.FromControl(terminal).WorkingArea;
            int top = terminal.Bounds.Bottom + (int)(6 * terminal.DpiScale);
            int height = Math.Max((int)(200 * terminal.DpiScale), Math.Min(frame.Height, visible.Bottom - top));
            return new Rectangle(frame.Left, top, frame.Width, height);
        }

        void Navigating(CoreWebView2NavigationStartingEventArgs e)
        {
            string address = e.Uri ?? "";
            if (IsTerminal(address) || address.StartsWith("about:", StringComparison.Ordinal) || address.StartsWith("data:", StringComparison.Ordinal)
                || address.StartsWith("blob:", StringComparison.Ordinal)) return;
            // Anything else is another site: it opens in the browser, never in the Terminal's window.
            OpenOutside(address);
            e.Cancel = true;
        }

        static void OpenOutside(string address)
        {
            Uri url;
            if (!Uri.TryCreate(address, UriKind.Absolute, out url)) return;
            if (url.Scheme == "http" || url.Scheme == "https" || url.Scheme == "mailto")
                try { Process.Start(new ProcessStartInfo(url.AbsoluteUri) { UseShellExecute = true }); } catch (Exception) { }
        }

        // ── Downloads, permissions, the page's dialogs ──────────────────────────────────────────────────────────────

        /// A download goes to Downloads with a name no other file there has, and Explorer shows it when it is done.
        void Download(CoreWebView2DownloadStartingEventArgs e)
        {
            string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads");
            string name = Path.GetFileName(e.ResultFilePath ?? "").Trim();
            if (name.Length == 0 || name.StartsWith(".", StringComparison.Ordinal)) name = "download" + name;
            string stem = Path.GetFileNameWithoutExtension(name), ext = Path.GetExtension(name);
            string target = Path.Combine(folder, name);
            for (int n = 2; File.Exists(target); n++) target = Path.Combine(folder, stem + " " + n + ext);
            e.ResultFilePath = target;
            e.Handled = true;  // no browser download bubble: Explorer shows the file
            CoreWebView2DownloadOperation operation = e.DownloadOperation;
            operation.StateChanged += (s, a) =>
            {
                if (operation.State != CoreWebView2DownloadState.Completed) return;
                try { Process.Start("explorer.exe", "/select,\"" + operation.ResultFilePath + "\""); } catch (Exception) { }
                Record("downloaded", "name", Path.GetFileName(operation.ResultFilePath));
            };
        }

        /// Calls (phemacast/agent_view/candidate/call.mjs): the Terminal's own page asks for the microphone and camera only
        /// after the person allowed it on the Terminal's card, so the app grants its own origin's main frame and nothing
        /// else; an agent view's confined frame (FrameCreated) or any other site is refused, as on the Mac.
        void Permission(CoreWebView2 core, CoreWebView2PermissionRequestedEventArgs e, bool mainFrame)
        {
            bool media = e.PermissionKind == CoreWebView2PermissionKind.Microphone || e.PermissionKind == CoreWebView2PermissionKind.Camera;
            if (!media) return;  // everything else: WebView2's own prompt
            bool mine = mainFrame && IsTerminal(e.Uri);
            e.State = mine ? CoreWebView2PermissionState.Allow : CoreWebView2PermissionState.Deny;
            Record("media", "granted", mine, "kind", e.PermissionKind.ToString());
        }

        /// The page's alert, confirm, prompt and leave questions, in the app's language with the page's title.
        void PageDialog(HostForm window, CoreWebView2ScriptDialogOpeningEventArgs e)
        {
            CoreWebView2Deferral deferral = e.GetDeferral();
            window.BeginInvoke(new Action(() =>
            {
                try
                {
                    string title = window.Text;
                    if (e.Kind == CoreWebView2ScriptDialogKind.Alert) { Question.Ask(window, title, e.Message, new[] { WindowWords.Ok }, 0, 0, null); }
                    else if (e.Kind == CoreWebView2ScriptDialogKind.Confirm) { if (Question.Ask(window, title, e.Message, new[] { WindowWords.Ok, WindowWords.Cancel }, 0, 1, null) == 0) e.Accept(); }
                    else if (e.Kind == CoreWebView2ScriptDialogKind.Prompt)
                    {
                        TextBox field = new TextBox { Text = e.DefaultText ?? "", Width = 320 };
                        if (Question.Ask(window, title, e.Message, new[] { WindowWords.Ok, WindowWords.Cancel }, 0, 1, field) == 0) { e.ResultText = field.Text; e.Accept(); }
                    }
                    else if (Question.Ask(window, title, WindowWords.LeavePage, new[] { WindowWords.Leave, WindowWords.Stay }, 1, 1, null) == 0) e.Accept();
                }
                finally { deferral.Complete(); }
            }));
        }

        /// The page's right-click menu keeps editing (cut, copy, paste, select all, spelling, emoji) and links' and pictures'
        /// copy; browsing (back, reload, save page, print, inspect) is the Terminal's own business, as on the Mac.
        static readonly string[] Browsing = { "back", "forward", "reload", "saveAs", "savePageAs", "print", "createQrCode", "share", "inspectElement",
                                              "openLinkInNewWindow", "saveLinkAs", "saveImageAs", "openImageInNewWindow", "saveMediaAs", "saveFrameAs",
                                              "webCapture", "screenshot", "openLinkInNewTab", "other" };
        void ContextMenu(CoreWebView2ContextMenuRequestedEventArgs e)
        {
            IList<CoreWebView2ContextMenuItem> items = e.MenuItems;
            for (int i = items.Count - 1; i >= 0; i--)
                if (Array.IndexOf(Browsing, items[i].Name) >= 0 && trace.Length == 0) items.RemoveAt(i);
            // No separator left at either end or twice in a row.
            for (int i = items.Count - 1; i >= 0; i--)
            {
                bool separator = items[i].Kind == CoreWebView2ContextMenuItemKind.Separator;
                if (separator && (i == 0 || i == items.Count - 1 || items[i - 1].Kind == CoreWebView2ContextMenuItemKind.Separator)) items.RemoveAt(i);
            }
            if (items.Count == 0) e.Handled = true;
        }

        // ── Closing and quitting ────────────────────────────────────────────────────────────────────────────────────

        /// A window's close button (or Alt+F4, or the page's own close): its pages are asked first; the Terminal window's
        /// close asks for every window, since its Phemas' windows close with it. Windows shutting down never waits.
        void Closing(HostForm window, FormClosingEventArgs e)
        {
            if (window.CloseAnswered || e.CloseReason == CloseReason.WindowsShutDown || e.CloseReason == CloseReason.TaskManagerClosing) return;
            e.Cancel = true;
            ConfirmClose(window, false, go =>
            {
                if (!go || window.IsDisposed) return;
                window.CloseAnswered = true;
                window.Close();
            });
        }

        void Closed(HostForm window)
        {
            Record("closed", "role", window.Role.ToString().ToLowerInvariant());
            if (window == starting) { starting = null; startingReady = null; }
            if (window == terminal)
            {
                SaveFrame(window.ToolbarMode == "grown" ? (window.BeforeGrow ?? window.Bounds)
                          : window.WindowState == FormWindowState.Normal ? window.Bounds : window.RestoreBounds,
                          window.ToolbarMode == "off" ? "terminal" : "toolbar");
                terminal = null;
                // Closing the Terminal window closes its Phemas' windows; it opens them again next time (decision 3).
                foreach (HostForm other in others.ToArray()) { other.CloseAnswered = true; other.Close(); }
            }
            else others.Remove(window);
            window.BeginInvoke(new Action(() => { if (All.Count == 0) Shown(false); }));
        }

        void Moved(HostForm window)
        {
            if (!window.IsHandleCreated) return;
            Send(window, Place(window));
            if (window.Role == HostForm.Roles.Terminal && window.ToolbarMode == "on" && window.Height <= 120 * window.DpiScale) SaveFrame(window.Bounds, "toolbar");
        }

        /// Before windows close or the app quits: every page concerned is asked what it holds unsaved (the Terminal page
        /// answers for its Phemas' windows too), and when anything is, the person chooses Save, Don't Save or Cancel.
        /// `done(true)` lets the close or quit go on. A page that doesn't answer in time holds nothing to ask about. Before
        /// that, when the close removes what a Phema's view keeps (`keeps`, named only when not quitting), the person
        /// chooses Close or Cancel. `window` null: every window (Quit).
        public void ConfirmClose(HostForm window, bool quitting, Action<bool> done)
        {
            if (asking) { done(false); return; }
            List<KeyValuePair<HostForm, string>> targets = new List<KeyValuePair<HostForm, string>>();
            if (window == null)
            {
                if (terminal != null) targets.Add(new KeyValuePair<HostForm, string>(terminal, "all"));
                else foreach (HostForm other in others) targets.Add(new KeyValuePair<HostForm, string>(other, "self"));
            }
            else targets.Add(new KeyValuePair<HostForm, string>(window, window == terminal ? "all" : "self"));
            targets.RemoveAll(t => t.Key == starting);  // the starting page holds nothing to ask about
            if (targets.Count == 0) { done(true); return; }
            asking = true;
            Record("close-asked", "quitting", quitting, "windows", targets.Select(t => t.Key.Role.ToString().ToLowerInvariant()).ToArray());
            List<Unsaved> found = new List<Unsaved>();
            int left = targets.Count;
            foreach (KeyValuePair<HostForm, string> target in targets)
            {
                HostForm each = target.Key;
                Dictionary<string, object> request = new Dictionary<string, object>();
                request["step"] = "list"; request["scope"] = target.Value; request["quitting"] = quitting;
                Ask(each, request, 10, value =>
                {
                    Dictionary<string, object> answer = value as Dictionary<string, object>;
                    object rows;
                    if (answer != null && answer.TryGetValue("items", out rows) && rows is IEnumerable)
                        foreach (object row in ((IEnumerable)rows).Cast<object>().Take(50))
                        {
                            Unsaved item = Unsaved.From(row, each);
                            if (item != null) found.Add(item);
                        }
                    if (--left > 0) return;
                    Record("unsaved", "items", found.Select(i => (object)new Dictionary<string, object> { { "id", i.Id }, { "kind", i.Kind }, { "line", i.Line(null) } }).ToArray());
                    List<Unsaved> removing = quitting ? new List<Unsaved>() : found.Where(i => i.Kind == "keeps").ToList();
                    List<Unsaved> unsaved = found.Where(i => i.Kind != "keeps").ToList();
                    if (removing.Count > 0 && !ConfirmRemove(removing))
                    {
                        asking = false;
                        Record("close-answered", "go", false);
                        done(false);
                        return;
                    }
                    if (unsaved.Count == 0) { asking = false; done(true); return; }
                    Decide(unsaved, quitting, new Dictionary<string, string>(), go =>
                    {
                        asking = false;
                        Record("close-answered", "go", go);
                        done(go);
                    });
                });
            }
        }

        /// Asks the page's close handler (retisHost v2) with `request`; null when it has none or doesn't answer in time.
        void Ask(HostForm window, Dictionary<string, object> request, int seconds, Action<object> done)
        {
            string id = "ask-" + (++nextAsk);
            bool finished = false;
            Action<object> finish = value => { if (finished) return; finished = true; answers.Remove(id); done(value); };
            answers[id] = finish;
            Timer timeout = new Timer { Interval = seconds * 1000 };
            timeout.Tick += (s, e) => { timeout.Stop(); timeout.Dispose(); finish(null); };
            timeout.Start();
            if (window.IsDisposed || window.Web.CoreWebView2 == null) { finish(null); return; }
            Dictionary<string, object> message = new Dictionary<string, object>();
            message["type"] = "ask"; message["id"] = id; message["request"] = request;
            Send(window, message);
        }

        /// The question itself: the unsaved items, then Save (or Try Again, or Show when none can be saved from here),
        /// Don't Save and Cancel, in Windows' order.
        void Decide(List<Unsaved> items, bool quitting, Dictionary<string, string> failed, Action<bool> done)
        {
            List<Unsaved> savable = items.Where(i => i.CanSave).ToList();
            string title = failed.Count == 0 ? (quitting ? WindowWords.SaveBeforeQuitting : WindowWords.SaveBeforeClosing) : WindowWords.NotSavedTitle;
            List<string> lines = items.Select(i => { string reason; return "• " + i.Line(failed.TryGetValue(i.Id, out reason) ? reason : null); }).ToList();
            string first = savable.Count == 0 ? WindowWords.Show : failed.Count == 0 ? WindowWords.Save : WindowWords.TryAgain;
            int answer = Choose(title, lines, new[] { first, WindowWords.DontSave, WindowWords.Cancel }, 0, 2, new[] { "save", "discard", "cancel" });
            if (answer == 0 && savable.Count == 0)
            {
                // Nothing here can save it: its window comes forward, and the close waits for the person.
                Unsaved item = items[0];
                Raise(item.Window);
                Dictionary<string, object> show = new Dictionary<string, object>();
                show["step"] = "show"; show["id"] = item.Id;
                Ask(item.Window, show, 5, v => { });
                done(false);
            }
            else if (answer == 0)
            {
                Save(savable, results =>
                {
                    List<Unsaved> left = items.Where(i => !(results.ContainsKey(i.Id) && results[i.Id].Key)).ToList();
                    if (left.Count == 0) { done(true); return; }
                    Dictionary<string, string> reasons = new Dictionary<string, string>();
                    foreach (Unsaved i in left) if (results.ContainsKey(i.Id) && !results[i.Id].Key) reasons[i.Id] = results[i.Id].Value;
                    Decide(left, quitting, reasons, done);
                });
            }
            else done(answer == 1);
        }

        /// What closing removes: each Phema and what its view keeps, that it goes to Recently closed, and Close or Cancel.
        /// Cancel is the default button, so a stray Enter keeps everything. True when the close may go on.
        bool ConfirmRemove(List<Unsaved> items)
        {
            List<string> names = items.Select(i => i.Label).Where(l => l.Length > 0).Distinct().ToList();
            string title = names.Count == 1 ? WindowWords.ClosePhema(names[0]) : WindowWords.CloseThese;
            List<string> lines = new List<string> { WindowWords.ClosingRemoves };
            lines.AddRange(items.Select(i => "• " + i.Line(null)));
            lines.Add(WindowWords.GoesToRecent);
            return Choose(title, lines, new[] { WindowWords.Close, WindowWords.Cancel }, 1, 1, new[] { "close", "cancel" }) == 0;
        }

        /// Shows the question (or, in a developer run, takes the next scripted answer) and answers the button's index.
        int Choose(string title, List<string> lines, string[] buttons, int accept, int cancel, string[] names)
        {
            Record("question", "title", title, "lines", lines.ToArray(), "buttons", buttons);
            if (scriptedAnswers.Count > 0)
            {
                if (!string.IsNullOrEmpty(pictures)) Question.Picture(title, string.Join(Environment.NewLine, lines), buttons, accept, pictures);
                string next = scriptedAnswers.Dequeue();
                int index = Array.IndexOf(names, next == "show" ? "save" : next);
                return index >= 0 ? index : cancel;
            }
            HostForm owner = terminal ?? others.FirstOrDefault();
            return Question.Ask(owner, title, string.Join(Environment.NewLine, lines), buttons, accept, cancel, null);
        }

        /// Saves the items with each page's own save steps; answers id → (saved, reason).
        void Save(List<Unsaved> items, Action<Dictionary<string, KeyValuePair<bool, string>>> done)
        {
            SavingPanel panel = new SavingPanel(WindowWords.Saving);
            Dictionary<string, KeyValuePair<bool, string>> results = new Dictionary<string, KeyValuePair<bool, string>>();
            List<IGrouping<HostForm, Unsaved>> groups = items.GroupBy(i => i.Window).ToList();
            int left = groups.Count;
            foreach (IGrouping<HostForm, Unsaved> group in groups)
            {
                Dictionary<string, object> request = new Dictionary<string, object>();
                request["step"] = "save"; request["ids"] = group.Select(i => (object)i.Id).ToArray();
                // A view's own save may take up to a minute (AgentView#save); a Retis Window's a little more.
                Ask(group.Key, request, 75, value =>
                {
                    Dictionary<string, object> answer = value as Dictionary<string, object>;
                    object rows;
                    if (answer != null && answer.TryGetValue("results", out rows) && rows is IEnumerable)
                        foreach (object row in (IEnumerable)rows)
                        {
                            Dictionary<string, object> r = row as Dictionary<string, object>;
                            if (r == null || !(r.ContainsKey("id") && r["id"] is string)) continue;
                            object saved;
                            string reason = r.ContainsKey("reason") ? Convert.ToString(r["reason"]) ?? "" : "";
                            reason = new string(reason.Select(c => char.IsControl(c) ? ' ' : c).ToArray());
                            if (reason.Length > 200) reason = reason.Substring(0, 200);
                            results[(string)r["id"]] = new KeyValuePair<bool, string>(r.TryGetValue("saved", out saved) && saved is bool && (bool)saved, reason);
                        }
                    if (--left > 0) return;
                    panel.Close();
                    Record("saved", "results", results.Select(p => (object)new Dictionary<string, object> { { "id", p.Key }, { "saved", p.Value.Key }, { "reason", p.Value.Value } }).ToArray());
                    done(results);
                });
            }
        }

        // ── Developer runs ──────────────────────────────────────────────────────────────────────────────────────────

        public void Record(string name, params object[] pairs)
        {
            if (trace.Length == 0) return;
            Dictionary<string, object> line = new Dictionary<string, object>();
            line["event"] = name;
            for (int i = 0; i + 1 < pairs.Length; i += 2) line[(string)pairs[i]] = pairs[i + 1];
            line["at"] = (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds;
            try { File.AppendAllText(trace, json.Serialize(line) + "\n"); } catch (IOException) { }
        }

        /// RETIS_HOST_PICTURES: a `snap` file asks for a picture of each window's page as drawn, at its real size.
        async void TakePicturesIfAsked()
        {
            string ask = Path.Combine(pictures, "snap");
            if (!File.Exists(ask)) return;
            string label = "";
            try { label = File.ReadAllText(ask).Trim(); File.Delete(ask); } catch (IOException) { return; }
            int n = 0;
            List<object> taken = new List<object>();
            foreach (HostForm window in All)
            {
                if (window.Web.CoreWebView2 == null) continue;
                string name = (label.Length > 0 ? label + "-" : "") + window.Role.ToString().ToLowerInvariant() + "-" + (++n) + ".png";
                try
                {
                    using (FileStream file = File.Create(Path.Combine(pictures, name)))
                        await window.Web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, file);
                    Dictionary<string, object> shot = new Dictionary<string, object>();
                    shot["file"] = name; shot["title"] = window.Text; shot["frame"] = Screens.PageRect(window.Bounds);
                    shot["toolbar"] = window.ToolbarMode; shot["frameless"] = window.Frameless; shot["scale"] = window.DpiScale;
                    shot["shape"] = window.Shape.Select(r => (object)new object[] { r.X, r.Y, r.Width, r.Height }).ToArray();
                    taken.Add(shot);
                }
                catch (Exception error) { Record("pictureFailed", "message", error.Message); }
            }
            Record("pictures", "label", label, "windows", taken.ToArray());
        }
    }

    /// A question in a window of its own, as Windows asks: a title, the lines, and the buttons from left to right.
    static class Question
    {
        static Form Build(string title, string text, string[] buttons, int accept, int cancel, Control field, out Button[] made)
        {
            Form form = new Form();
            form.Text = "Retis Terminal";
            form.Font = SystemFonts.MessageBoxFont;
            form.FormBorderStyle = FormBorderStyle.FixedDialog;
            form.MaximizeBox = false;
            form.MinimizeBox = false;
            form.ShowIcon = false;
            form.ShowInTaskbar = false;
            form.StartPosition = FormStartPosition.CenterParent;
            form.AutoSize = true;
            form.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            FlowLayoutPanel layout = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(18, 16, 18, 14) };
            layout.Controls.Add(new Label { Text = title, AutoSize = true, MaximumSize = new Size(460, 0), Font = new Font(SystemFonts.MessageBoxFont.FontFamily, 11f, FontStyle.Bold), ForeColor = Color.FromArgb(0x00, 0x33, 0x99), Margin = new Padding(0, 0, 0, 10) });
            if (!string.IsNullOrEmpty(text)) layout.Controls.Add(new Label { Text = text, AutoSize = true, MaximumSize = new Size(460, 0), Margin = new Padding(0, 0, 0, 14) });
            if (field != null) { field.Margin = new Padding(0, 0, 0, 14); layout.Controls.Add(field); }
            FlowLayoutPanel row = new FlowLayoutPanel { FlowDirection = FlowDirection.LeftToRight, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Anchor = AnchorStyles.Right, Margin = new Padding(0) };
            made = new Button[buttons.Length];
            for (int i = 0; i < buttons.Length; i++)
            {
                int index = i;
                Button button = new Button { Text = buttons[i], AutoSize = true, MinimumSize = new Size(88, 0), Margin = new Padding(i == 0 ? 0 : 8, 0, 0, 0) };
                button.Click += (s, e) => { form.Tag = index; form.DialogResult = DialogResult.OK; };
                row.Controls.Add(button);
                made[i] = button;
            }
            layout.Controls.Add(row);
            form.Controls.Add(layout);
            form.AcceptButton = made[accept];
            form.CancelButton = made[cancel];
            form.Tag = cancel;
            return form;
        }

        public static int Ask(IWin32Window owner, string title, string text, string[] buttons, int accept, int cancel, Control field)
        {
            Button[] made;
            using (Form form = Build(title, text, buttons, accept, cancel, field, out made))
            {
                form.Shown += (s, e) => { form.Activate(); made[accept].Focus(); };
                if (owner == null) { form.StartPosition = FormStartPosition.CenterScreen; form.TopMost = true; }
                form.ShowDialog(owner);
                return (int)form.Tag;
            }
        }

        /// Developer runs only: the question as drawn, question-<n>.png in `folder`.
        public static void Picture(string title, string text, string[] buttons, int accept, string folder)
        {
            Button[] made;
            using (Form form = Build(title, text, buttons, accept, buttons.Length - 1, null, out made))
            {
                form.StartPosition = FormStartPosition.Manual;
                form.Location = new Point(-32000, -32000);
                form.Show();
                using (Bitmap picture = new Bitmap(form.Width, form.Height))
                {
                    form.DrawToBitmap(picture, new Rectangle(0, 0, form.Width, form.Height));
                    int taken = Directory.GetFiles(folder, "question-*.png").Length;
                    picture.Save(Path.Combine(folder, "question-" + (taken + 1) + ".png"), ImageFormat.Png);
                }
                form.Close();
            }
        }
    }

    /// While the pages save: a small window that counts the seconds (every wait shows its seconds, AGENTS.md).
    class SavingPanel
    {
        readonly Form form = new Form();
        readonly Label label = new Label();
        readonly Timer timer = new Timer();
        readonly DateTime started = DateTime.UtcNow;

        readonly Func<int, string> words;

        /// `words` says what it waits for, with the seconds: WindowWords.Saving, or WindowWords.Checking (#901).
        public SavingPanel(Func<int, string> words)
        {
            this.words = words;
            form.Text = "Retis Terminal";
            form.Font = SystemFonts.MessageBoxFont;
            form.FormBorderStyle = FormBorderStyle.FixedToolWindow;
            form.ControlBox = false;
            form.ShowInTaskbar = false;
            form.TopMost = true;
            form.StartPosition = FormStartPosition.CenterScreen;
            form.ClientSize = new Size(240, 56);
            label.Dock = DockStyle.Fill;
            label.TextAlign = ContentAlignment.MiddleCenter;
            label.Text = words(0);
            form.Controls.Add(label);
            timer.Interval = 1000;
            timer.Tick += (s, e) => label.Text = words((int)(DateTime.UtcNow - started).TotalSeconds);
            timer.Start();
            form.Show();
        }

        public void Close() { timer.Stop(); form.Close(); }
    }

    /// A developer's run of this app against a Terminal that is already running on this PC (`--terminal-url <address>` or
    /// RETIS_TERMINAL_URL): the app starts and stops nothing and reads no key; it only shows that Terminal.
    static class DevTerminal
    {
        public static string Address(string[] args)
        {
            string text = Environment.GetEnvironmentVariable("RETIS_TERMINAL_URL") ?? "";
            int index = Array.IndexOf(args, "--terminal-url");
            if (index >= 0 && index + 1 < args.Length) text = args[index + 1];
            Uri url;
            if (!Uri.TryCreate(text, UriKind.Absolute, out url) || url.Scheme != "http" || (url.Host != "127.0.0.1" && url.Host != "localhost")) return null;
            return url.AbsoluteUri;
        }
    }
}
