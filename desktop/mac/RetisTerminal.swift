// Retis Terminal for macOS: a Dock app, with a menu-bar item, that starts the Terminal and shows it in windows of its own.
//
// The Terminal itself is Python (Contents/Resources/kit) run with the bundled Python (Contents/Resources/python).
// This shell only: keeps the vault key in the Keychain, asks packaging/desktop/retis_desktop.py to start, stop,
// report and check for updates, and opens the address it prints. The address carries this launch's
// local-access secret, so it goes straight to the Terminal's window (or the browser) and is never shown.
//
// Floating layout P7 (plan B, Alvin 2026-12-01): the Terminal page shows in a window of this app, and in Separate
// windows each Phema's Retis Window is a native window of its own, with no address bar or caption, on any screen.
// The pages stay the Terminal's own; this app only gives them windows, and a small retisHost to place them.
//
// Closing and quitting (Alvin, 2026-12-06: "if choose close or quit, all windows should receive closing request and if
// anything need to save, display a dialog to ask user if he want to save. the icon should display correctly"): before
// a window closes or the app quits, the pages are asked what is unsaved (retisHost v2 `closing`), and the person chooses
// Save, Don't Save or Cancel. The Dock icon shows the whole time the app runs; closing the last window leaves it
// running, and its Dock icon and menu-bar item open the Terminal again. When closing a Phema's window takes that Phema
// out of the workspace (Separate windows) and its view keeps content in it, the person first chooses Close or Cancel
// (Alvin, 2026-12-14); quitting keeps every window, so it never asks that.
import Cocoa
import Security
import WebKit

private let product = "Retis Terminal"
private let checkEvery: TimeInterval = 3600  // hourly; the controller reads the feed at most every 12 hours
private let stopAttempts = 5  // each waits up to two minutes for a start in progress

/// The app speaks the Terminal's language (Alvin, D17 "Follow Terminal"), else the Mac's first preferred language:
/// Traditional Chinese (zh-Hant, zh-TW, zh-HK, zh-MO), Simplified Chinese (zh-Hans, zh-CN, zh-SG) or English; the
/// Terminal's Japanese, Spanish and French show it in English. Its words are read each time, so they follow.
private enum Words {
    static func language(_ preferred: String?) -> String {
        guard let tag = preferred?.lowercased() else { return "zh-Hant" }
        let parts = tag.split(whereSeparator: { $0 == "-" || $0 == "_" }).map(String.init)
        guard parts.first == "zh" else { return "en" }
        // The script decides (zh-Hans-CN, zh-Hant-HK); without one, the region (zh-CN, zh-SG are Simplified).
        if parts.contains("hant") { return "zh-Hant" }
        if parts.contains("hans") || parts.contains("cn") || parts.contains("sg") { return "zh-Hans" }
        return "zh-Hant"
    }
    /// A Terminal language as the app's: its two Chinese, else English.
    static func fromTerminal(_ code: String) -> String { code == "zh-Hant" || code == "zh-Hans" ? code : "en" }
    /// Whether the Terminal has a language a person chose: its file names one.
    private(set) static var chosen = false
    private(set) static var current = read()
    /// Read the language again (the menu as it opens, an update check's answer); true when it changed.
    @discardableResult static func refresh() -> Bool {
        let was = current
        current = read()
        return was != current
    }
    /// The Terminal's language (runtime.py remember_language writes it to its folder), else the Mac's first preferred
    /// language. A run that names its language (-AppleLanguages, as the tests do) speaks it: the file is not read.
    private static func read() -> String {
        let file = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Retis Terminal/terminal/ui-language.json")
        if !CommandLine.arguments.contains("-AppleLanguages"), let data = FileManager.default.contents(atPath: file.path),
           let value = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
           let code = value["uiLanguage"] as? String, !code.isEmpty {
            chosen = true
            return fromTerminal(code)
        }
        chosen = false
        return language(Locale.preferredLanguages.first)
    }
    static func t(_ hant: String, _ hans: String, _ en: String) -> String {
        current == "zh-Hant" ? hant : current == "zh-Hans" ? hans : en
    }
    static var open: String { t("開啟", "打开", "Open") }
    static var report: String { t("儲存問題報告", "保存问题报告", "Save Problem Report") }
    static var update: String { t("檢查更新", "检查更新", "Check for Updates") }
    static var quit: String { t("結束", "退出", "Quit") }
    static var starting: String { t("啟動中…", "正在启动…", "Starting…") }
    static var running: String { t("執行中", "正在运行", "Running") }
    static var stopping: String { t("正在結束…", "正在退出…", "Stopping…") }
    static var failed: String { t("無法啟動", "无法启动", "Not running") }
    static var stopFailed: String { t("無法結束", "无法退出", "Couldn't stop") }
    static var tryAgain: String { t("再試一次", "再试一次", "Try Again") }
    static var quitAnyway: String { t("仍要結束", "仍要退出", "Quit Anyway") }
    static var later: String { t("稍後", "稍后", "Later") }
    static var download: String { t("下載", "下载", "Download") }
    static var howToInstall: String { t("安裝說明", "安装说明", "How to Install") }
    static var ok: String { t("好", "好", "OK") }
    static var openInBrowser: String { t("在瀏覽器開啟", "在浏览器打开", "Open in Browser") }
    static var hide: String { t("隱藏 Retis Terminal", "隐藏 Retis Terminal", "Hide Retis Terminal") }
    static var quitApp: String { t("結束 Retis Terminal", "退出 Retis Terminal", "Quit Retis Terminal") }
    static var edit: String { t("編輯", "编辑", "Edit") }
    static var undo: String { t("還原", "撤销", "Undo") }
    static var redo: String { t("重做", "重做", "Redo") }
    static var cut: String { t("剪下", "剪切", "Cut") }
    static var copy: String { t("拷貝", "拷贝", "Copy") }
    static var paste: String { t("貼上", "粘贴", "Paste") }
    static var selectAll: String { t("全選", "全选", "Select All") }
    static var window: String { t("視窗", "窗口", "Window") }
    static var minimize: String { t("縮到最小", "最小化", "Minimize") }
    static var zoom: String { t("縮放", "缩放", "Zoom") }
    static var closeWindow: String { t("關閉視窗", "关闭窗口", "Close Window") }
    static var cancel: String { t("取消", "取消", "Cancel") }
    static var save: String { t("儲存", "保存", "Save") }
    static var dontSave: String { t("不儲存", "不保存", "Don't Save") }
    static var show: String { t("顯示", "显示", "Show") }
    static var saveBeforeClosing: String { t("關閉前要儲存變更嗎？", "关闭前要保存更改吗？", "Save changes before closing?") }
    static var saveBeforeQuitting: String { t("結束前要儲存變更嗎？", "退出前要保存更改吗？", "Save changes before quitting?") }
    static var notSavedTitle: String { t("有些變更無法儲存", "有些更改无法保存", "Some changes couldn't be saved") }
    static var openToSave: String { t("請開啟它再儲存", "请打开它再保存", "open it to save") }
    static var workspace: String { t("工作區", "工作区", "Workspace") }
    static var stillSaving: String { t("仍在儲存", "仍在保存", "still saving") }
    static var notApplied: String { t("變更尚未套用", "更改尚未应用", "changes not applied") }
    static var dialog: String { t("對話框", "对话框", "Dialog") }
    static var close: String { t("關閉", "关闭", "Close") }
    static var closeThese: String { t("要關閉這些 Phema 嗎？", "要关闭这些 Phema 吗？", "Close these Phemas?") }
    static var closingRemoves: String { t("關閉會移除它保存的內容：", "关闭会移除它保存的内容：", "Closing removes what it keeps:") }
    static var goesToRecent: String { t("它會移到「最近關閉」，7 天內可原樣重新開啟。", "它会移到“最近关闭”，7 天内可原样重新打开。",
                                "It goes to Recently closed, where you can reopen it as it was for 7 days.") }
    /// The starting page's two lines (#720); {0} is where its script counts the seconds.
    static var startingSeconds: String { t("正在啟動 Retis Terminal… {0} 秒", "正在启动 Retis Terminal… {0} 秒", "Starting Retis Terminal… {0} s") }
    static var firstStart: String { t("安裝或更新後第一次啟動，可能需要約一分鐘。", "安装或更新后第一次启动，可能需要约一分钟。",
                              "The first start after installing or updating can take about a minute.") }
    static var startingTerminal: String { t("正在啟動 Retis Terminal…", "正在启动 Retis Terminal…", "Starting Retis Terminal…") }
    static var secondsUnit: String { t("秒", "秒", "s") }
    static var notAnswering: String { t("Retis Terminal 沒有回應", "Retis Terminal 没有响应", "Retis Terminal isn't answering") }
    static var notAnsweringAdvice: String {
        t("它的視窗等了 2 分鐘仍無法載入。可以再試一次，或儲存問題報告附在問題回報中。",
          "它的窗口等了 2 分钟仍无法加载。可以再试一次，或保存问题报告附在问题反馈中。",
          "Its window waited 2 minutes and still couldn't load it. Try again, or save a problem report to attach to an issue.")
    }
    static var chooseOpen: String {
        t("請在選單列圖示的選單選「開啟」再試一次。", "请在菜单栏图标的菜单中选择“打开”再试一次。",
          "Choose Open in the menu bar icon's menu to try again.")
    }
    static var showDownloads: String { t("顯示下載項目", "显示下载", "Show Downloads") }
    static func downloading(_ file: String) -> String {
        t("瀏覽器正在下載 \(file)。", "浏览器正在下载 \(file)。", "Your browser is downloading \(file).")
    }
    static var openWhenDownloaded: String {
        t("下載完成後，請從「下載項目」開啟它。", "下载完成后，请从“下载”文件夹打开它。", "Open it from Downloads when it finishes.")
    }
    static func closePhema(_ name: String) -> String { t("要關閉 \(name) 嗎？", "要关闭 \(name) 吗？", "Close \(name)?") }
    static func saving(_ seconds: Int) -> String { t("儲存中… \(seconds) 秒", "保存中… \(seconds) 秒", "Saving… \(seconds) s") }
    static func couldntSave(_ reason: String) -> String {
        reason.isEmpty ? t("無法儲存", "无法保存", "couldn't save") : t("無法儲存：\(reason)", "无法保存：\(reason)", "couldn't save: \(reason)")
    }
}

/// One piece of unsaved work a page reported (Terminal web/unsaved-work.js): its Phema's or dialog's own title and what
/// is unsaved, as the page gave them, with this app's own words around them. Kind `keeps` is apart: what a view keeps in
/// its window, which closing that window removes; nothing saves it.
private struct Unsaved {
    let id: String, kind: String, label: String, what: String, state: String, canSave: Bool

    init?(_ value: Any) {
        func text(_ key: String, _ limit: Int) -> String {
            let raw = (value as? [String: Any])?[key] as? String ?? ""
            let flat = raw.components(separatedBy: .controlCharacters).joined(separator: " ").trimmingCharacters(in: .whitespaces)
            return String(flat.prefix(limit))
        }
        guard let row = value as? [String: Any], let id = row["id"] as? String, !id.isEmpty, id.count <= 200,
              let kind = row["kind"] as? String, ["view", "dialog", "workspace", "keeps"].contains(kind) else { return nil }
        self.id = id
        self.kind = kind
        label = text("label", 120)
        what = text("what", 200)
        state = text("state", 20)
        canSave = kind != "keeps" && row["canSave"] as? Bool == true
    }

    /// One line of the dialog; `reason` when its save just failed.
    func line(failed reason: String? = nil) -> String {
        var line: String
        switch kind {
        case "workspace": line = Words.workspace + " — " + (state == "saving" ? Words.stillSaving : Words.couldntSave(what))
        case "dialog": line = (label.isEmpty ? Words.dialog : label) + " — " + Words.notApplied
        default: line = (label.isEmpty ? "Phema" : label) + (what.isEmpty ? "" : " — " + what)
        }
        if kind == "keeps" { return line }
        if let reason { line += " (" + Words.couldntSave(reason) + ")" } else if !canSave { line += " (" + Words.openToSave + ")" }
        return line
    }
}

/// While the pages save: a small panel that counts the seconds (every wait shows its seconds, AGENTS.md).
private final class SavingPanel {
    private let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 240, height: 56), styleMask: [.titled, .hudWindow, .utilityWindow],
                                backing: .buffered, defer: false)
    private let label = NSTextField(labelWithString: Words.saving(0))
    private var timer: Timer?
    private let started = Date()

    init() {
        panel.title = product
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        label.alignment = .center
        label.frame = NSRect(x: 12, y: 16, width: 216, height: 22)
        panel.contentView?.addSubview(label)
        panel.center()
        panel.orderFrontRegardless()
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            guard let self else { return }
            self.label.stringValue = Words.saving(Int(Date().timeIntervalSince(self.started)))
        }
        RunLoop.main.add(timer!, forMode: .common)
    }

    func close() { timer?.invalidate(); panel.orderOut(nil) }
}

/// The key that encrypts saved API keys and sessions in the Terminal's vault; kept in this Mac's Keychain only.
private enum VaultKey {
    static let service = "ai.retis.terminal"
    static let account = "vault-key"

    enum Problem: Error { case keychain(OSStatus) }

    static func load() throws -> String {
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                    kSecAttrAccount as String: account, kSecReturnData as String: true]
        var item: CFTypeRef?
        let found = SecItemCopyMatching(query as CFDictionary, &item)
        if found == errSecSuccess, let data = item as? Data, let key = String(data: data, encoding: .utf8) {
            return key
        }
        // Only a missing key is made anew: a refused or locked Keychain must never replace the key the vault uses.
        guard found == errSecItemNotFound else { throw Problem.keychain(found) }
        var bytes = [UInt8](repeating: 0, count: 32)
        guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else { throw Problem.keychain(errSecParam) }
        let key = Data(bytes).base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_")
        let add: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                  kSecAttrAccount as String: account, kSecAttrLabel as String: "\(product) vault key",
                                  kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
                                  kSecValueData as String: Data(key.utf8)]
        let added = SecItemAdd(add as CFDictionary, nil)
        guard added == errSecSuccess else { throw Problem.keychain(added) }
        return key
    }
}

/// Starts not yet begun when the app quits: they are skipped, so nothing starts the Terminal after the app has gone.
private final class StartGate {
    private let lock = NSLock()
    private var cancelled = false
    func cancel() { lock.lock(); cancelled = true; lock.unlock() }
    var isCancelled: Bool { lock.lock(); defer { lock.unlock() }; return cancelled }
}

private struct Controller {
    /// Start and stop run one after another, in the order asked: Quit never overtakes a start it was asked after.
    static let lifecycle = DispatchQueue(label: "ai.retis.terminal.lifecycle")
    /// This launch's name: the controller cancels a start of this launch that reaches it after this launch's stop.
    let session = UUID().uuidString
    let gate = StartGate()
    let resources = Bundle.main.resourceURL!
    var python: URL { resources.appendingPathComponent("python/bin/python3") }
    var script: URL { resources.appendingPathComponent("kit/retis_desktop.py") }
    var state: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent(product)
    }
    var vaultKey = ""

    /// Run one controller command off the main thread and hand its JSON line back on the main thread; start and stop
    /// go through one serial queue.
    func run(_ arguments: [String], done: @escaping ([String: Any]) -> Void) {
        let command = arguments.first ?? ""
        let queue = command == "start" || command == "stop" ? Self.lifecycle : DispatchQueue.global(qos: .userInitiated)
        queue.async {
            let result = command == "start" && self.gate.isCancelled
                ? ["error": "Retis Terminal is quitting.", "cancelled": true] : self.runNow(arguments)
            DispatchQueue.main.async { done(result) }
        }
    }

    /// Quit: starts still queued are skipped; one already running finishes before the stop queued after it.
    func cancelStarts() { gate.cancel() }

    func runNow(_ arguments: [String]) -> [String: Any] {
        let process = Process()
        process.executableURL = python
        process.arguments = ["-I", script.path] + arguments
        var environment = ProcessInfo.processInfo.environment
        for name in ["PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP"] { environment.removeValue(forKey: name) }
        environment["ATTAS_TERMINAL_VAULT_KEY"] = vaultKey
        environment["RETIS_DESKTOP_SESSION"] = session
        process.environment = environment
        process.currentDirectoryURL = FileManager.default.homeDirectoryForCurrentUser
        let output = Pipe()
        process.standardOutput = output
        try? FileManager.default.createDirectory(at: state, withIntermediateDirectories: true)
        let errors = state.appendingPathComponent("desktop-stderr.log")
        if !FileManager.default.fileExists(atPath: errors.path) { FileManager.default.createFile(atPath: errors.path, contents: nil) }
        let errorLog = try? FileHandle(forWritingTo: errors)
        errorLog?.seekToEndOfFile()
        process.standardError = errorLog ?? FileHandle.nullDevice
        do { try process.run() } catch { return ["error": "\(error.localizedDescription)"] }
        let data = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        try? errorLog?.close()
        let lines = String(decoding: data, as: UTF8.self).split(separator: "\n")
        for line in lines.reversed() {
            if let value = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any] { return value }
        }
        return ["error": "The Terminal controller stopped with code \(process.terminationStatus)."]
    }
}


// MARK: - The Terminal in windows of this app (floating layout P7)

/// A screen as the page's retisHost gives it: points from the top left of the main screen, named as Chrome's
/// Window Management API names them, so the page treats both alike.
private func screenRecord(_ screen: NSScreen) -> [String: Any] {
    let top = NSScreen.screens.first?.frame.maxY ?? screen.frame.maxY
    let f = screen.frame, v = screen.visibleFrame
    return ["label": screen.localizedName, "left": f.minX, "top": top - f.maxY, "width": f.width, "height": f.height,
            "availLeft": v.minX, "availTop": top - v.maxY, "availWidth": v.width, "availHeight": v.height,
            "isPrimary": screen == NSScreen.screens.first, "devicePixelRatio": screen.backingScaleFactor]
}

/// A window frame in the page's coordinates (top left of the main screen, y down), and back.
private func pageRect(_ rect: NSRect) -> [String: Any] {
    let top = NSScreen.screens.first?.frame.maxY ?? rect.maxY
    return ["x": rect.minX, "y": top - rect.maxY, "width": rect.width, "height": rect.height]
}
private func cocoaRect(x: Double, y: Double, width: Double, height: Double) -> NSRect {
    let top = NSScreen.screens.first?.frame.maxY ?? 0
    return NSRect(x: x, y: Double(top) - y - height, width: width, height: height)
}

/// The page's own bar moves its window: the page says where the bar is and where the controls on it are (CSS
/// pixels from the top left of the page), and a press there drags the window instead of reaching the page.
private final class HostWebView: WKWebView {
    override func mouseDown(with event: NSEvent) {
        if let window = window as? HostWindow {
            let point = pagePoint(event.locationInWindow)
            if window.drags(at: point) {
                if event.clickCount == 2 { window.titleBarDoubleClicked() } else { window.performDrag(with: event) }
                return
            }
            // The Phema's name on the bar is a button, and where people grab a window: a press that moves drags the
            // window, a press that doesn't is the button's click (Alvin, 2026-12-01: "the window top bar can't drag").
            if window.softRects.contains(where: { $0.contains(point) }) {
                dragOrClick(event, in: window)
                return
            }
        }
        super.mouseDown(with: event)
    }

    private func dragOrClick(_ down: NSEvent, in window: HostWindow) {
        let start = down.locationInWindow
        while let next = window.nextEvent(matching: [.leftMouseDragged, .leftMouseUp], until: .distantFuture, inMode: .eventTracking, dequeue: true) {
            if next.type == .leftMouseUp {
                super.mouseDown(with: down)
                super.mouseUp(with: next)
                return
            }
            if hypot(next.locationInWindow.x - start.x, next.locationInWindow.y - start.y) >= 4 {
                window.performDrag(with: down)
                return
            }
        }
    }

    /// A toolbar answers the first click, also while another window is in front (a window's first click only brings
    /// it forward).
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool {
        (window as? HostWindow).map { $0.role == .terminal && $0.toolbarMode != "off" } ?? false
    }

    func pagePoint(_ point: NSPoint) -> NSPoint {
        let p = convert(point, from: nil), scale = max(0.1, pageZoom * magnification)
        return NSPoint(x: p.x / scale, y: (isFlipped ? p.y : bounds.height - p.y) / scale)
    }
}

private final class HostWindow: NSWindow {
    enum Role: String { case terminal, retis, page }
    let role: Role
    let web: HostWebView
    var dragRects: [NSRect] = [], noDragRects: [NSRect] = [], softRects: [NSRect] = []
    /// The Terminal window's toolbar state in Separate windows: off, on (floating, small), grown (a dialog is open).
    var toolbarMode = "off"
    var beforeGrow: NSRect?
    var titleWatch: NSKeyValueObservation?

    init(role: Role, web: HostWebView, frame: NSRect) {
        self.role = role
        self.web = web
        super.init(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        isReleasedWhenClosed = false
        tabbingMode = .disallowed
        contentView = web
        if role == .retis { setTitleBarHidden(true) }
        minSize = role == .terminal ? NSSize(width: 420, height: 48) : NSSize(width: 320, height: 200)
    }

    required init?(coder: NSCoder) { nil }

    /// The Retis Window and the toolbar draw their own bar where the caption was; the window's buttons stay.
    func setTitleBarHidden(_ hidden: Bool) {
        if hidden { styleMask.insert(.fullSizeContentView) } else { styleMask.remove(.fullSizeContentView) }
        titlebarAppearsTransparent = hidden
        titleVisibility = hidden ? .hidden : .visible
    }

    func drags(at point: NSPoint) -> Bool {
        dragRects.contains { $0.contains(point) } && !noDragRects.contains { $0.contains(point) }
    }

    /// Double-clicking the bar does what the Mac's setting says a title bar's double-click does.
    func titleBarDoubleClicked() {
        if role == .terminal && toolbarMode != "off" { return }  // the toolbar stays a strip
        switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") {
        case "Minimize": performMiniaturize(nil)
        case "None": break
        default: performZoom(nil)
        }
    }
}

/// Forwards the page's messages without the content controller keeping the windows alive.
private final class WeakMessages: NSObject, WKScriptMessageHandler {
    weak var target: TerminalWindows?
    init(_ target: TerminalWindows) { self.target = target }
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.received(message)
    }
}

/// The starting page, the same as the Windows app's (RetisWindows.cs StartingTemplate): its two lines in the app's
/// language, dark or light as the Mac is, and one script that counts the seconds since it opened.
private let startingTemplate = """
<!DOCTYPE html>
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
"""

/// The Terminal's windows in this app: the Terminal page's window (the Retis Terminal toolbar in Separate windows)
/// and the windows its pages open: each Phema's Retis Window, and the Terminal's other pages.
final class TerminalWindows: NSObject, WKUIDelegate, WKNavigationDelegate, NSWindowDelegate, WKDownloadDelegate {
    private var terminal: HostWindow?
    private var others: [HostWindow] = []
    private var origin: URL?
    private let content = WKUserContentController()
    private var downloads: [ObjectIdentifier: URL] = [:]
    /// Developer runs only: each host event as a JSON line (RETIS_HOST_TRACE).
    private let trace: FileHandle?
    /// Called when the first window opens and after the last one closes.
    var shown: (Bool) -> Void = { _ in }
    /// Whether a close question is open now.
    private var asking = false
    /// Developer runs only (RETIS_HOST_TRACE): answers for the close questions, in order (save, cancel, discard, show),
    /// so tests run the flow without a person; each question is in the trace.
    private var scriptedAnswers: [String] = []
    /// Developer runs only (RETIS_HOST_TRACE): a folder for a picture of each close question, drawn as the person would
    /// see it, for reviewing its words and layout (RETIS_HOST_PICTURES).
    private var pictures: URL?
    /// The Terminal window's address (with this launch's local-access secret), when it was opened and whether it says it
    /// is waiting, until its page loads: a page that can't load because the Terminal isn't answering yet is tried again,
    /// instead of leaving a white window.
    private var waiting: (address: URL, opened: Date, shown: Bool)?
    private var retry: DispatchWorkItem?
    /// How long the window tries: the controller's own wait for a start (retis_desktop.py BUSY_WAIT).
    private static let waitLimit: TimeInterval = 120
    /// Called once the Terminal window has tried for waitLimit and the Terminal still doesn't answer.
    var unreachable: () -> Void = {}

    override init() {
        let path = ProcessInfo.processInfo.environment["RETIS_HOST_TRACE"] ?? ""
        if !path.isEmpty {
            FileManager.default.createFile(atPath: path, contents: nil)
            trace = FileHandle(forWritingAtPath: path)
            scriptedAnswers = (ProcessInfo.processInfo.environment["RETIS_HOST_ANSWERS"] ?? "").split(separator: ",").map(String.init)
            let folder = ProcessInfo.processInfo.environment["RETIS_HOST_PICTURES"] ?? ""
            pictures = folder.isEmpty ? nil : URL(fileURLWithPath: folder, isDirectory: true)
        } else {
            trace = nil
        }
        super.init()
        content.add(WeakMessages(self), name: "retisHost")
        installScript()
        NotificationCenter.default.addObserver(self, selector: #selector(screensChanged),
                                               name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    private var all: [HostWindow] { (terminal.map { [$0] } ?? []) + others }
    var hasWindows: Bool { !all.isEmpty }

    /// Show the Terminal at this address: its window comes forward when it is open, else opens and loads it. The
    /// starting window (showStarting) loads it in place.
    func open(_ address: URL) {
        let joining = starting.flatMap { $0 === terminal ? $0 : nil }
        starting = nil
        if joining == nil, let terminal, terminal.isVisible || terminal.isMiniaturized {
            NSApp.activate(ignoringOtherApps: true)
            terminal.deminiaturize(nil)
            terminal.makeKeyAndOrderFront(nil)
            // A window still waiting for the Terminal, or that gave up, loads it again: Open is how the person tries again.
            if !isTerminal(terminal.web.url) { load(address, in: terminal) }
            return
        }
        let window = joining ?? makeWindow(.terminal, configuration: terminalConfiguration(),
                                           frame: savedFrame("RetisTerminalFrame") ?? defaultTerminalFrame())
        terminal = window
        load(address, in: window)
        show(window)
        record(["event": "opened", "role": "terminal"])
    }

    private func terminalConfiguration() -> WKWebViewConfiguration {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.userContentController = content
        // The Terminal page opens its Phemas' windows itself, also when it restores them at start.
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = true
        configuration.applicationNameForUserAgent = "RetisTerminal"
        return configuration
    }

    /// The Terminal window while the Terminal starts (#720): it opens at once with a page that counts the seconds,
    /// instead of an error page or nothing for a minute, and open(_:) loads the Terminal in it once the Terminal answers.
    /// Nothing of the Terminal's is in it yet, so closing it asks nothing.
    private var starting: HostWindow?

    func showStarting() {
        if let terminal {
            NSApp.activate(ignoringOtherApps: true)
            terminal.deminiaturize(nil)
            terminal.makeKeyAndOrderFront(nil)
            return
        }
        let window = makeWindow(.terminal, configuration: terminalConfiguration(),
                                frame: savedFrame("RetisTerminalFrame") ?? defaultTerminalFrame())
        terminal = window
        starting = window
        window.web.loadHTMLString(startingPage(), baseURL: nil)
        show(window)
        record(["event": "starting"])
    }

    /// The start failed: the starting window goes before the app says why.
    func closeStarting() {
        guard let window = starting else { return }
        starting = nil
        window.close()
    }

    private func startingPage() -> String {
        func escaped(_ text: String) -> String {
            text.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
                .replacingOccurrences(of: ">", with: "&gt;")
        }
        let line = Words.startingSeconds.components(separatedBy: "{0}")
        return startingTemplate.replacingOccurrences(of: "%LANG%", with: Words.current)
            .replacingOccurrences(of: "%BEFORE%", with: escaped(line[0]))
            .replacingOccurrences(of: "%AFTER%", with: escaped(line.count > 1 ? line[1] : ""))
            .replacingOccurrences(of: "%NOTE%", with: escaped(Words.firstStart))
    }

    /// Loads the Terminal page in its window; while the Terminal doesn't answer yet, the window tries again (waiting).
    private func load(_ address: URL, in window: HostWindow) {
        var parts = URLComponents(url: address, resolvingAgainstBaseURL: false)
        parts?.path = ""; parts?.query = nil; parts?.fragment = nil
        origin = parts?.url
        retry?.cancel()
        waiting = (address, Date(), false)
        window.web.load(URLRequest(url: address))
    }

    /// What the Terminal window shows while the Terminal doesn't answer: a line with the seconds since `since` counting
    /// (every wait shows its seconds, AGENTS.md), or a line with `detail` under it.
    private func waitPage(_ title: String, _ detail: String? = nil, since: Date? = nil) -> String {
        func escape(_ text: String) -> String {
            text.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;").replacingOccurrences(of: ">", with: "&gt;")
        }
        let seconds = since.map { start -> String in
            let waited = max(0, Date().timeIntervalSince(start))
            return " <span id=\"seconds\">\(Int(waited))</span> \(escape(Words.secondsUnit))<script>const start = Date.now() - \(Int(waited * 1000));"
                + " setInterval(() => { document.getElementById('seconds').textContent = Math.floor((Date.now() - start) / 1000); }, 1000);</script>"
        } ?? ""
        let more = detail.map { "<p>\(escape($0))</p>" } ?? ""
        return """
            <!DOCTYPE html><html lang="\(Words.current)"><head><meta charset="utf-8"><title>\(product)</title><style>
            :root { color-scheme: light dark; } body { margin: 0; height: 100vh; display: flex; flex-direction: column;
            align-items: center; justify-content: center; font: 13px -apple-system, sans-serif; } p { margin: 4px 16px; text-align: center; }
            </style></head><body><p>\(escape(title))\(seconds)</p>\(more)</body></html>
            """
    }

    /// The Terminal's windows close; the Terminal page reopens its Phemas' windows next time (decision 3). Only after
    /// the person answered about unsaved work (confirmClose).
    func closeAll() {
        for window in all { window.close() }
    }

    // MARK: Closing and quitting

    enum CloseScope { case all, window(NSWindow) }

    /// Before windows close or the app quits: every page concerned is asked what it holds unsaved (the Terminal page
    /// answers for its Phemas' windows too), and when anything is, the person chooses Save, Don't Save or Cancel.
    /// `done(true)` lets the close or quit go on. A page that doesn't answer in time (or is from before retisHost v2)
    /// holds nothing to ask about. Before that, when the close removes what a Phema's view keeps (`keeps` items, which a
    /// page names only when it isn't `quitting`), the person chooses Close or Cancel.
    func confirmClose(_ scope: CloseScope, quitting: Bool, done: @escaping (Bool) -> Void) {
        guard !asking else { done(false); return }  // one question at a time
        var targets: [(HostWindow, String)] = []
        switch scope {
        case .all: targets = terminal.map { [($0, "all")] } ?? others.map { ($0, "self") }
        case .window(let window):
            guard let window = window as? HostWindow else { done(true); return }
            targets = [(window, window === terminal ? "all" : "self")]
        }
        targets.removeAll { $0.0 === starting }  // the starting page holds nothing to ask about
        guard !targets.isEmpty else { done(true); return }
        asking = true
        record(["event": "close-asked", "quitting": quitting, "windows": targets.map { $0.0.role.rawValue }])
        var found: [(HostWindow, Unsaved)] = [], left = targets.count
        for (window, scope) in targets {
            ask(window, ["step": "list", "scope": scope, "quitting": quitting], timeout: 10) { value in
                let rows = (value as? [String: Any])?["items"] as? [Any] ?? []
                found += rows.prefix(50).compactMap(Unsaved.init).map { (window, $0) }
                left -= 1
                guard left == 0 else { return }
                self.record(["event": "unsaved", "items": found.map { ["id": $0.1.id, "kind": $0.1.kind, "line": $0.1.line()] }])
                let removing = quitting ? [] : found.filter { $0.1.kind == "keeps" }, unsaved = found.filter { $0.1.kind != "keeps" }
                if !removing.isEmpty, !self.confirmRemove(removing) {
                    self.asking = false
                    self.record(["event": "close-answered", "go": false])
                    done(false)
                    return
                }
                guard !unsaved.isEmpty else { self.asking = false; done(true); return }
                self.decide(unsaved, quitting: quitting) { go in
                    self.asking = false
                    self.record(["event": "close-answered", "go": go])
                    done(go)
                }
            }
        }
    }

    /// Calls the page's close handler (retisHost v2) with `request`; nil when it has none or doesn't answer in time.
    private func ask(_ window: HostWindow, _ request: [String: Any], timeout: TimeInterval, done: @escaping (Any?) -> Void) {
        var finished = false
        let finish: (Any?) -> Void = { value in
            guard !finished else { return }
            finished = true
            done(value)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + timeout) { finish(nil) }
        window.web.callAsyncJavaScript("return window.__retisHostClosing ? await window.__retisHostClosing(request) : null;",
                                       arguments: ["request": request], in: nil, in: .page) { result in
            if case .success(let value) = result { finish(value is NSNull ? nil : value) } else { finish(nil) }
        }
    }

    /// The question itself: the unsaved items, then Save (or Try Again, or Show when none can be saved from here),
    /// Cancel and Don't Save, as Mac apps ask.
    private func decide(_ items: [(HostWindow, Unsaved)], quitting: Bool, failed: [String: String] = [:], done: @escaping (Bool) -> Void) {
        let savable = items.filter { $0.1.canSave }
        let title = failed.isEmpty ? (quitting ? Words.saveBeforeQuitting : Words.saveBeforeClosing) : Words.notSavedTitle
        let lines = items.map { "• " + $0.1.line(failed: failed[$0.1.id]) }
        let first = savable.isEmpty ? Words.show : failed.isEmpty ? Words.save : Words.tryAgain
        let answer = choose(title: title, lines: lines, buttons: [first, Words.cancel, Words.dontSave])
        switch answer {
        case 0 where savable.isEmpty:
            // Nothing here can save it: its window comes forward, and the close waits for the person.
            if let (window, item) = items.first {
                NSApp.activate(ignoringOtherApps: true)
                window.makeKeyAndOrderFront(nil)
                ask(window, ["step": "show", "id": item.id], timeout: 5) { _ in }
            }
            done(false)
        case 0:
            save(savable) { results in
                let left = items.filter { results[$0.1.id]?.0 != true }
                guard !left.isEmpty else { done(true); return }
                var reasons: [String: String] = [:]
                for (_, item) in left { if let (saved, reason) = results[item.id], !saved { reasons[item.id] = reason } }
                self.decide(left, quitting: quitting, failed: reasons, done: done)
            }
        case 1: done(false)
        default: done(true)
        }
    }

    /// What closing removes: each Phema and what its view keeps, that it goes to Recently closed, and Cancel or Close.
    /// Cancel is the default button, so a stray Return keeps everything. True when the close may go on.
    private func confirmRemove(_ items: [(HostWindow, Unsaved)]) -> Bool {
        let names = Array(Set(items.map { $0.1.label }.filter { !$0.isEmpty }))
        let title = names.count == 1 ? Words.closePhema(names[0]) : Words.closeThese
        let lines = [Words.closingRemoves] + items.map { "• " + $0.1.line() } + [Words.goesToRecent]
        return choose(title: title, lines: lines, buttons: [Words.cancel, Words.close], destructive: 1) == 1
    }

    /// Shows the alert (or, in a developer run, takes the next scripted answer) and answers the button's index. Three
    /// buttons are Save, Cancel and Don't Save; two are Cancel and the close, `destructive` marking the close.
    private func choose(title: String, lines: [String], buttons: [String], destructive: Int? = nil) -> Int {
        record(["event": "question", "title": title, "lines": lines, "buttons": buttons])
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = lines.joined(separator: "\n")
        for name in buttons { alert.addButton(withTitle: name) }
        if buttons.count == 3 {
            alert.buttons[1].keyEquivalent = "\u{1b}"
            alert.buttons[2].keyEquivalent = "d"
            alert.buttons[2].keyEquivalentModifierMask = .command
        } else {
            // Return is Cancel, in every language (AppKit treats a button titled "Cancel" apart only in English).
            alert.buttons[0].keyEquivalent = "\r"
            alert.buttons[1].keyEquivalent = ""
        }
        if let destructive, #available(macOS 11.0, *) { alert.buttons[destructive].hasDestructiveAction = true }
        if !scriptedAnswers.isEmpty {
            if let folder = pictures { picture(of: alert, in: folder) }
            let next = scriptedAnswers.removeFirst()
            let answers = buttons.count == 3 ? ["save": 0, "show": 0, "cancel": 1, "discard": 2] : ["cancel": 0, "close": 1]
            return answers[next] ?? (buttons.count == 3 ? 1 : 0)
        }
        NSApp.activate(ignoringOtherApps: true)
        switch alert.runModal() {
        case .alertFirstButtonReturn: return 0
        case .alertSecondButtonReturn: return 1
        default: return 2
        }
    }

    /// Developer runs only: the question as drawn, question-<n>.png in `folder`.
    private func picture(of alert: NSAlert, in folder: URL) {
        alert.layout()
        guard let view = alert.window.contentView, let image = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        view.cacheDisplay(in: view.bounds, to: image)
        let taken = (try? FileManager.default.contentsOfDirectory(atPath: folder.path))?.filter { $0.hasPrefix("question-") }.count ?? 0
        try? image.representation(using: .png, properties: [:])?.write(to: folder.appendingPathComponent("question-\(taken + 1).png"))
    }

    /// Saves the items with each page's own save steps; answers id → (saved, reason).
    private func save(_ items: [(HostWindow, Unsaved)], done: @escaping ([String: (Bool, String)]) -> Void) {
        let panel = SavingPanel()
        var results: [String: (Bool, String)] = [:]
        var groups: [ObjectIdentifier: (HostWindow, [String])] = [:]
        for (window, item) in items { groups[ObjectIdentifier(window), default: (window, [])].1.append(item.id) }
        var left = groups.count
        for (window, ids) in groups.values {
            // A view's own save may take up to a minute (AgentView#save); a Retis Window's a little more.
            ask(window, ["step": "save", "ids": ids], timeout: 75) { value in
                for row in (value as? [String: Any])?["results"] as? [Any] ?? [] {
                    guard let row = row as? [String: Any], let id = row["id"] as? String else { continue }
                    let reason = String((row["reason"] as? String ?? "").components(separatedBy: .controlCharacters).joined(separator: " ").prefix(200))
                    results[id] = (row["saved"] as? Bool == true, reason)
                }
                left -= 1
                guard left == 0 else { return }
                panel.close()
                self.record(["event": "saved", "results": results.map { ["id": $0.key, "saved": $0.value.0, "reason": $0.value.1] }])
                done(results)
            }
        }
    }

    // A window's close button (or ⌘W): its pages are asked first; the Terminal window's close asks for every window,
    // since its Phemas' windows close with it.
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        guard let window = sender as? HostWindow, window !== starting else { return true }
        confirmClose(.window(window), quitting: false) { [weak window] go in
            guard go, let window else { return }
            window.close()  // close() doesn't ask again
        }
        return false
    }

    private func makeWindow(_ role: HostWindow.Role, configuration: WKWebViewConfiguration, frame: NSRect) -> HostWindow {
        let web = HostWebView(frame: NSRect(origin: .zero, size: frame.size), configuration: configuration)
        web.uiDelegate = self
        web.navigationDelegate = self
        web.allowsBackForwardNavigationGestures = false
        if #available(macOS 13.3, *) { web.isInspectable = trace != nil }
        let window = HostWindow(role: role, web: web, frame: frame)
        window.title = product
        window.delegate = self
        window.titleWatch = web.observe(\.title, options: [.new]) { [weak window] view, _ in
            let title = view.title ?? ""
            window?.title = title.isEmpty ? product : title
        }
        return window
    }

    private func show(_ window: HostWindow) {
        let first = all.filter { $0.isVisible }.isEmpty
        if first { shown(true) }
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }

    // MARK: retisHost

    /// The page's retisHost: the screens and this window's place, and messages to place it, bring it forward, make the
    /// Terminal window the toolbar, and say where its bar is. Only the Terminal's own pages get it, in their main frame.
    private func installScript() {
        content.removeAllUserScripts()
        let screens = json(NSScreen.screens.map(screenRecord))
        let errors = trace == nil ? "" : """
            addEventListener('error', e => post({type: 'error', message: String(e.message || e)}));
            addEventListener('unhandledrejection', e => post({type: 'error', message: String(e.reason && e.reason.message || e.reason)}));
            """
        let source = """
            (() => {
              if (window.retisHost) return;
              const post = message => { try { window.webkit.messageHandlers.retisHost.postMessage(message); } catch (e) {} };
              const copy = value => value == null ? null : JSON.parse(JSON.stringify(value));
              const listeners = new Set();
              let screens = \(screens), screen = null, frame = null, closer = null;
              const host = Object.freeze({
                kind: 'mac', version: 2,
                get screens() { return copy(screens) || []; },
                get screen() { return copy(screen); },
                get frame() { return copy(frame); },
                place(rect) { post({type: 'place', rect: copy(rect)}); },
                raise() { post({type: 'raise'}); },
                toolbar(mode, height) { post({type: 'toolbar', mode: String(mode), height: Number(height) || 0}); },
                regions(value) { post({type: 'regions', drag: copy(value && value.drag) || [], noDrag: copy(value && value.noDrag) || [], soft: copy(value && value.soft) || [], names: copy(value && value.names) || []}); },
                on(listener) { if (typeof listener === 'function') listeners.add(listener); return () => listeners.delete(listener); },
                // v2: the page answers this app's close requests: {step: 'list', scope}, {step: 'save', ids}, {step: 'show', id}.
                closing(fn) { closer = typeof fn === 'function' ? fn : null; },
              });
              Object.defineProperty(window, 'retisHost', {value: host});
              Object.defineProperty(window, '__retisHostClosing', {value: async request => closer ? copy(await closer(copy(request))) : null});
              Object.defineProperty(window, '__retisHostEvent', {value: event => {
                if (!event || typeof event !== 'object') return;
                if (event.screens) screens = event.screens;
                if (event.screen) screen = event.screen;
                if (event.frame) frame = event.frame;
                for (const listener of [...listeners]) { try { listener(copy(event)); } catch (e) { setTimeout(() => { throw e; }); } }
              }});
              \(errors)
              post({type: 'hello'});
            })();
            """
        content.addUserScript(WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: true))
    }

    private func json(_ value: Any) -> String {
        guard let data = try? JSONSerialization.data(withJSONObject: value) else { return "null" }
        return String(decoding: data, as: UTF8.self)
    }

    private func send(_ window: HostWindow, _ event: [String: Any]) {
        window.web.evaluateJavaScript("window.__retisHostEvent && window.__retisHostEvent(\(json(event)))", completionHandler: nil)
    }

    private func place(of window: HostWindow) -> [String: Any] {
        ["type": "frame", "frame": pageRect(window.frame),
         "screen": screenRecord(window.screen ?? NSScreen.main ?? NSScreen.screens[0])]
    }

    @objc private func screensChanged() {
        installScript()
        let screens = NSScreen.screens.map(screenRecord)
        for window in all {
            send(window, ["type": "screens", "screens": screens])
            send(window, place(of: window))
        }
        record(["event": "screens", "count": screens.count])
    }

    private func isTerminal(_ url: URL?) -> Bool {
        guard let url, let origin else { return false }
        return url.scheme == origin.scheme && url.host == origin.host && url.port == origin.port
    }

    private func isTerminal(_ origin: WKSecurityOrigin) -> Bool {
        guard let mine = self.origin else { return false }
        return origin.protocol == mine.scheme && origin.host == mine.host && origin.port == (mine.port ?? 0)
    }

    fileprivate func received(_ message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, isTerminal(message.frameInfo.securityOrigin),
              let window = all.first(where: { $0.web === message.webView }),
              let body = message.body as? [String: Any], let type = body["type"] as? String else { return }
        switch type {
        case "hello":
            var event = place(of: window)
            event["type"] = "hello"
            event["screens"] = NSScreen.screens.map(screenRecord)
            send(window, event)
        case "place":
            guard let rect = body["rect"] as? [String: Any], let frame = frame(from: rect) else { return }
            window.setFrame(frame, display: true)
            record(["event": "placed", "role": window.role.rawValue, "frame": pageRect(window.frame)])
        case "raise":
            NSApp.activate(ignoringOtherApps: true)
            window.deminiaturize(nil)
            window.makeKeyAndOrderFront(nil)
            record(["event": "raised", "role": window.role.rawValue])
        case "toolbar":
            guard window.role == .terminal, let mode = body["mode"] as? String, ["off", "on", "grown"].contains(mode) else { return }
            let height = (body["height"] as? NSNumber)?.doubleValue ?? 0
            setToolbar(window, mode, height: height.isFinite ? height : 0)
        case "regions":
            window.dragRects = rects(body["drag"])
            window.noDragRects = rects(body["noDrag"])
            window.softRects = rects(body["soft"])
            if trace != nil { recordHits(window, names: body["names"] as? [String] ?? []) }
        case "error":
            record(["event": "pageError", "role": window.role.rawValue, "message": String(describing: body["message"] ?? "")])
        default:
            break
        }
    }

    /// A place the page asked for, kept to a sensible size and on a screen there is.
    private func frame(from rect: [String: Any]) -> NSRect? {
        let values = ["x", "y", "width", "height"].compactMap { (rect[$0] as? NSNumber)?.doubleValue }
        guard values.count == 4, values.allSatisfy({ $0.isFinite }) else { return nil }
        let width = min(max(values[2], 240), 20000), height = min(max(values[3], 48), 20000)
        return onScreen(cocoaRect(x: values[0], y: values[1], width: width, height: height))
    }

    private func rects(_ value: Any?) -> [NSRect] {
        guard let list = value as? [[NSNumber]] else { return [] }
        return list.prefix(400).compactMap { item in
            guard item.count == 4 else { return nil }
            let v = item.map { $0.doubleValue }
            guard v.allSatisfy({ $0.isFinite }) else { return nil }
            return NSRect(x: v[0], y: v[1], width: max(0, v[2]), height: max(0, v[3]))
        }
    }

    /// Developer runs: what a press on the bar and on a control in it reaches.
    private func recordHits(_ window: HostWindow, names: [String] = []) {
        guard let bar = window.dragRects.first, let frameView = window.contentView?.superview else { return }
        func reaches(_ point: NSPoint) -> String {
            let scale = max(0.1, window.web.pageZoom * window.web.magnification)
            let local = NSPoint(x: point.x * scale, y: window.web.isFlipped ? point.y * scale : window.web.bounds.height - point.y * scale)
            let hit = frameView.hitTest(frameView.convert(window.web.convert(local, to: nil), from: nil))
            let view = hit.map { $0 === window.web || $0.isDescendant(of: window.web) ? "page" : String(describing: type(of: $0)) } ?? "none"
            return "\(view)\(window.drags(at: point) ? "+drag" : "")"
        }
        // Past the window's own buttons: the page's bar, or macOS's title area, which moves the window too.
        var empty = NSPoint(x: bar.maxX - 4, y: bar.minY + min(10, bar.height / 2))
        var x = bar.minX + 100
        while x < bar.maxX { let p = NSPoint(x: x, y: empty.y); if window.drags(at: p) { empty = p; break }; x += 8 }
        var event: [String: Any] = ["event": "regions", "role": window.role.rawValue, "drag": window.dragRects.count,
                                    "noDrag": window.noDragRects.count, "bar": reaches(empty), "point": [empty.x, empty.y]]
        if let control = window.noDragRects.first { event["control"] = reaches(NSPoint(x: control.midX, y: control.midY)) }
        if let title = window.softRects.first { event["title"] = [title.midX, title.midY] }
        var controls: [String: [CGFloat]] = [:]
        for (name, rect) in zip(names, window.noDragRects) where !name.isEmpty && controls[name] == nil { controls[name] = [rect.midX, rect.midY] }
        event["controls"] = controls
        record(event)
    }

    // MARK: The toolbar

    /// Separate windows: the Terminal window becomes the small Retis Terminal toolbar, above other windows, with no
    /// caption; it grows while a dialog is open in it. One window: it is the Terminal window again, where it was.
    /// Separate windows: the Terminal window becomes the Retis Terminal toolbar, a strip above other windows with no
    /// caption. It is a toolbar, not a window (Alvin, 2026-12-01): 60 points high and see-through around the strip,
    /// so a menu or dialog it opens shows below the strip like a menu-bar menu, the window growing see-through just
    /// enough for it. One window: it is the Terminal window again, where it was.
    private func setToolbar(_ window: HostWindow, _ mode: String, height: Double = 0) {
        let was = window.toolbarMode
        guard mode != was || mode == "grown" else { return }
        if was == "off" {
            saveFrame(window.frame, "RetisTerminalFrame")
            window.setTitleBarHidden(true)
            window.level = .floating
            window.collectionBehavior.insert(.fullScreenAuxiliary)
            seeThrough(window, true)
            var strip = savedFrame("RetisToolbarFrame") ?? defaultToolbarFrame(on: window.screen)
            strip.origin.y = strip.maxY - 60
            strip.size.height = 60
            window.minSize = NSSize(width: 420, height: 60)
            window.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: 60)
            window.setFrame(onScreen(strip), display: true)
        }
        if mode == "grown" {
            if was != "grown" { window.beforeGrow = window.frame }
            let strip = window.beforeGrow ?? window.frame
            let visible = (window.screen ?? NSScreen.main ?? NSScreen.screens[0]).visibleFrame
            let tall = min(max(60, height > 0 ? height : 760), visible.height - 20)
            window.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
            window.setFrame(NSRect(x: strip.minX, y: strip.maxY - tall, width: strip.width, height: tall), display: true)
        } else if was == "grown", let before = window.beforeGrow {
            window.setFrame(before, display: true)
            window.beforeGrow = nil
            window.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: 60)
        }
        if mode == "off" {
            if was == "grown", let before = window.beforeGrow { window.setFrame(before, display: true) }
            window.beforeGrow = nil
            saveFrame(window.frame, "RetisToolbarFrame")
            window.level = .normal
            window.collectionBehavior.remove(.fullScreenAuxiliary)
            seeThrough(window, false)
            window.setTitleBarHidden(false)
            window.minSize = NSSize(width: 420, height: 48)
            window.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
            window.dragRects = []; window.noDragRects = []; window.softRects = []
            window.setFrame(savedFrame("RetisTerminalFrame") ?? defaultTerminalFrame(), display: true)
        }
        window.toolbarMode = mode
        // The shadow follows what shows: the strip, and its menu while one is open.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { window.invalidateShadow() }
        record(["event": "toolbar", "mode": mode, "frame": pageRect(window.frame), "seeThrough": !window.isOpaque])
    }

    /// A toolbar window draws only what its page draws: the strip and any menu or dialog it opens.
    private func seeThrough(_ window: HostWindow, _ on: Bool) {
        window.isOpaque = !on
        window.backgroundColor = on ? .clear : .windowBackgroundColor
        window.web.setValue(!on, forKey: "drawsBackground")
    }

    private func defaultTerminalFrame() -> NSRect {
        let visible = (NSScreen.main ?? NSScreen.screens[0]).visibleFrame
        let width = min(1280, visible.width - 80), height = min(860, visible.height - 80)
        return NSRect(x: visible.midX - width / 2, y: visible.midY - height / 2, width: width, height: height)
    }

    private func defaultToolbarFrame(on screen: NSScreen?) -> NSRect {
        let visible = (screen ?? NSScreen.main ?? NSScreen.screens[0]).visibleFrame
        let width = min(1280, visible.width - 40)  // every toolbar button keeps its word, Terminal commands included
        return NSRect(x: visible.minX + 20, y: visible.maxY - 60, width: width, height: 60)
    }

    private func savedFrame(_ key: String) -> NSRect? {
        guard let text = UserDefaults.standard.string(forKey: key) else { return nil }
        let rect = NSRectFromString(text)
        return rect.width >= 200 && rect.height >= 40 ? onScreen(rect) : nil
    }

    private func saveFrame(_ rect: NSRect, _ key: String) {
        UserDefaults.standard.set(NSStringFromRect(rect), forKey: key)
    }

    /// A frame kept on a screen there is: one off every screen moves onto the main screen.
    private func onScreen(_ rect: NSRect) -> NSRect {
        if NSScreen.screens.contains(where: { $0.visibleFrame.intersects(rect.insetBy(dx: 40, dy: 20)) }) { return rect }
        let visible = (NSScreen.main ?? NSScreen.screens[0]).visibleFrame
        let width = min(rect.width, visible.width), height = min(rect.height, visible.height)
        return NSRect(x: visible.midX - width / 2, y: visible.midY - height / 2, width: width, height: height)
    }

    // MARK: Windows the pages open

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        let url = action.request.url
        let blank = url == nil || url?.absoluteString == "" || url?.absoluteString == "about:blank"
        guard blank || isTerminal(url) else {
            if let url, ["http", "https", "mailto"].contains(url.scheme?.lowercased() ?? "") { NSWorkspace.shared.open(url) }
            return nil
        }
        // A Phema's Retis Window draws its own bar; Settings in a window of its own (panel=settings) keep the caption.
        let panel = URLComponents(url: url ?? URL(fileURLWithPath: "/"), resolvingAgainstBaseURL: false)?.queryItems?.contains { $0.name == "panel" } == true
        let role: HostWindow.Role = url?.path.hasSuffix("/phema-window.html") == true && !panel ? .retis : .page
        let width = windowFeatures.width?.doubleValue ?? 900, height = windowFeatures.height?.doubleValue ?? 640
        var frame: NSRect
        if let x = windowFeatures.x?.doubleValue, let y = windowFeatures.y?.doubleValue {
            frame = cocoaRect(x: x, y: y, width: width, height: height)
        } else {
            let from = webView.window?.frame ?? defaultTerminalFrame()
            frame = NSRect(x: from.minX + 40, y: from.maxY - 40 - height, width: width, height: height)
        }
        frame = belowToolbar(onScreen(frame))
        let window = makeWindow(role, configuration: configuration, frame: frame)
        others.append(window)
        show(window)
        record(["event": "opened", "role": role.rawValue, "path": url?.path ?? "", "frame": pageRect(window.frame)])
        return window.web
    }

    /// A new window that would sit under the floating toolbar strip opens just below it, so its bar stays in reach.
    private func belowToolbar(_ frame: NSRect) -> NSRect {
        guard let bar = terminal, bar.toolbarMode != "off", frame.intersects(bar.frame) else { return frame }
        let visible = (bar.screen ?? NSScreen.main ?? NSScreen.screens[0]).visibleFrame
        let top = bar.frame.minY - 6
        let height = max(200, min(frame.height, top - visible.minY))
        return NSRect(x: frame.minX, y: top - height, width: frame.width, height: height)
    }

    func webViewDidClose(_ webView: WKWebView) {
        all.first(where: { $0.web === webView })?.close()
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.shouldPerformDownload { decisionHandler(.download); return }
        guard action.targetFrame?.isMainFrame == true, let url = action.request.url else { decisionHandler(.allow); return }
        let scheme = url.scheme?.lowercased() ?? ""
        if isTerminal(url) || ["about", "blob", "data"].contains(scheme) { decisionHandler(.allow); return }
        // Anything else is another site: it opens in the browser, never in the Terminal's window.
        if ["http", "https", "mailto"].contains(scheme) { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        decisionHandler(!response.canShowMIMEType || disposition.lowercased().hasPrefix("attachment") ? .download : .allow)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webView.reload()
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        guard webView === terminal?.web, waiting != nil, isTerminal(webView.url) else { return }
        waiting = nil
        retry?.cancel()
        retry = nil
        record(["event": "loaded", "role": "terminal"])
    }

    /// The Terminal's page can't load while the Terminal isn't listening yet (it is still starting): instead of staying
    /// white, the window says it is starting, with the seconds, and tries again every second. After waitLimit it says the
    /// Terminal isn't answering, and the app offers Try Again and Save Problem Report.
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let failure = error as NSError
        guard let window = terminal, window.web === webView, let wait = waiting, failure.domain == NSURLErrorDomain,
              [NSURLErrorCannotConnectToHost, NSURLErrorNetworkConnectionLost, NSURLErrorTimedOut].contains(failure.code) else { return }
        let waited = Date().timeIntervalSince(wait.opened)
        record(["event": "notAnswering", "code": failure.code, "waited": waited])
        if waited >= Self.waitLimit {
            waiting = nil
            webView.loadHTMLString(waitPage(Words.notAnswering, Words.chooseOpen), baseURL: nil)
            DispatchQueue.main.async { [weak self] in self?.unreachable() }  // its alert runs outside WebKit's callback
            return
        }
        if !wait.shown {
            waiting?.shown = true
            webView.loadHTMLString(waitPage(Words.startingTerminal, since: wait.opened), baseURL: nil)
        }
        retry?.cancel()
        let again = DispatchWorkItem { [weak self, weak window] in
            guard let self, let window, window === self.terminal, let wait = self.waiting else { return }
            window.web.load(URLRequest(url: wait.address))
        }
        retry = again
        DispatchQueue.main.asyncAfter(deadline: .now() + 1, execute: again)
    }

    // MARK: Downloads, files and the page's alerts

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
        var name = (suggestedFilename as NSString).lastPathComponent.trimmingCharacters(in: .whitespaces)
        if name.isEmpty || name.hasPrefix(".") { name = "download" + name }
        let stem = (name as NSString).deletingPathExtension, ext = (name as NSString).pathExtension
        var target = folder.appendingPathComponent(name), n = 1
        while FileManager.default.fileExists(atPath: target.path) {
            n += 1
            target = folder.appendingPathComponent(ext.isEmpty ? "\(stem) \(n)" : "\(stem) \(n).\(ext)")
        }
        downloads[ObjectIdentifier(download)] = target
        completionHandler(target)
    }

    func downloadDidFinish(_ download: WKDownload) {
        if let target = downloads.removeValue(forKey: ObjectIdentifier(download)) {
            NSWorkspace.shared.activateFileViewerSelecting([target])
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloads.removeValue(forKey: ObjectIdentifier(download))
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = true
        if let window = webView.window {
            panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
        } else {
            completionHandler(panel.runModal() == .OK ? panel.urls : nil)
        }
    }

    private func ask(_ webView: WKWebView, _ text: String, buttons: [String], field: NSTextField? = nil,
                     done: @escaping (NSApplication.ModalResponse) -> Void) {
        let alert = NSAlert()
        alert.messageText = webView.title?.isEmpty == false ? webView.title! : product
        alert.informativeText = text
        for button in buttons { alert.addButton(withTitle: button) }
        alert.accessoryView = field
        if let window = webView.window { alert.beginSheetModal(for: window, completionHandler: done) } else { done(alert.runModal()) }
    }

    // Calls (phemacast/agent_view/candidate/call.mjs): the Terminal's own page asks for the microphone and camera only
    // after the person allowed it on the Terminal's card, so the app grants its own origin's main frame and nothing
    // else: an agent view's confined frame, a sign-in page or any other site is refused. macOS still asks the person
    // once for the app itself (NSMicrophoneUsageDescription, NSCameraUsageDescription). Checked in a WKWebView harness
    // on macOS 26 (forum-call-spike, 2026-12-13); the screen goes through WebKit's own picker, not this delegate.
    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        let mine = frame.isMainFrame && isTerminal(origin) && all.contains { $0.web === webView }
        record(["event": "media", "granted": mine, "type": type.rawValue])
        decisionHandler(mine ? .grant : .deny)
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        ask(webView, message, buttons: [Words.ok]) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        ask(webView, message, buttons: [Words.ok, Words.cancel]) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24))
        field.stringValue = defaultText ?? ""
        ask(webView, prompt, buttons: [Words.ok, Words.cancel], field: field) {
            completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil)
        }
    }

    // MARK: Window events

    private func host(_ notification: Notification) -> HostWindow? { notification.object as? HostWindow }

    func windowDidMove(_ notification: Notification) { moved(notification) }
    func windowDidResize(_ notification: Notification) { moved(notification) }
    func windowDidChangeScreen(_ notification: Notification) { moved(notification) }

    private func moved(_ notification: Notification) {
        guard let window = host(notification) else { return }
        send(window, place(of: window))
        if trace != nil, notification.name == NSWindow.didMoveNotification {
            record(["event": "moved", "role": window.role.rawValue, "frame": pageRect(window.frame)])
        }
        if window.role == .terminal && window.toolbarMode == "on" && window.frame.height <= 120 { saveFrame(window.frame, "RetisToolbarFrame") }
    }

    func windowWillClose(_ notification: Notification) {
        guard let window = host(notification) else { return }
        window.titleWatch = nil
        record(["event": "closed", "role": window.role.rawValue])
        if window === starting { starting = nil }
        if window === terminal {
            saveFrame(window.toolbarMode == "grown" ? (window.beforeGrow ?? window.frame) : window.frame,
                      window.toolbarMode == "off" ? "RetisTerminalFrame" : "RetisToolbarFrame")
            terminal = nil
            // Closing the Terminal window closes its Phemas' windows; it opens them again next time (decision 3).
            for other in others { other.close() }
        } else {
            others.removeAll { $0 === window }
        }
        window.web.stopLoading()
        DispatchQueue.main.async { [weak self] in
            guard let self, self.all.isEmpty else { return }
            self.shown(false)
        }
    }

    private func record(_ event: [String: Any]) {
        guard let trace else { return }
        var line = event
        line["at"] = Date().timeIntervalSince1970
        trace.write(Data((json(line) + "\n").utf8))
    }
}

/// A developer's run of this app against a Terminal that is already running on this Mac (`--terminal-url <address>`
/// or RETIS_TERMINAL_URL): the app starts and stops nothing and reads no key; it only shows that Terminal.
private enum DevTerminal {
    static let address: URL? = {
        let arguments = CommandLine.arguments
        var text = ProcessInfo.processInfo.environment["RETIS_TERMINAL_URL"] ?? ""
        if let index = arguments.firstIndex(of: "--terminal-url"), index + 1 < arguments.count { text = arguments[index + 1] }
        guard let url = URL(string: text), url.scheme == "http", ["127.0.0.1", "localhost"].contains(url.host ?? "") else { return nil }
        return url
    }()
}

/// The menus while the Terminal has a window here: the app's, Edit (copy and paste reach the page through it) and Window.
private func terminalMenu() -> NSMenu {
    let bar = NSMenu()
    func submenu(_ title: String, _ items: [(String, Selector?, String)]) -> NSMenu {
        let menu = NSMenu(title: title)
        for (name, action, key) in items {
            if name.isEmpty { menu.addItem(.separator()); continue }
            menu.addItem(withTitle: name, action: action, keyEquivalent: key)
        }
        let item = NSMenuItem()
        item.submenu = menu
        bar.addItem(item)
        return menu
    }
    _ = submenu(product, [(Words.hide, #selector(NSApplication.hide(_:)), "h"), ("", nil, ""),
                          (Words.quitApp, #selector(NSApplication.terminate(_:)), "q")])
    _ = submenu(Words.edit, [(Words.undo, Selector(("undo:")), "z"), (Words.redo, Selector(("redo:")), "Z"), ("", nil, ""),
                             (Words.cut, #selector(NSText.cut(_:)), "x"), (Words.copy, #selector(NSText.copy(_:)), "c"),
                             (Words.paste, #selector(NSText.paste(_:)), "v"), (Words.selectAll, #selector(NSText.selectAll(_:)), "a")])
    let windows = submenu(Words.window, [(Words.minimize, #selector(NSWindow.performMiniaturize(_:)), "m"),
                                         (Words.zoom, #selector(NSWindow.performZoom(_:)), ""), ("", nil, ""),
                                         (Words.closeWindow, #selector(NSWindow.performClose(_:)), "w")])
    NSApp.windowsMenu = windows
    return bar
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private var controller = Controller()
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    private let menu = NSMenu()
    private let statusLine = NSMenuItem(title: Words.starting, action: nil, keyEquivalent: "")
    private let updateLine = NSMenuItem(title: "", action: #selector(downloadUpdate), keyEquivalent: "")
    /// The menu's lines and the status line's words, kept so they follow the Terminal's language as the menu opens (A3).
    private var openItem = NSMenuItem(), browserItem = NSMenuItem(), updateItem = NSMenuItem(), quitItem = NSMenuItem()
    private var status: () -> String = { Words.starting }
    private var latest: String?
    /// The first New version window waits until the Terminal has a language, so it doesn't cover the language box in
    /// another language (A2); 30 minutes at most, then it shows anyway.
    private var languageWatch: Timer?
    private var languageWaitOver = false
    private var download: URL?
    /// Where the Terminal is: opening the app again while it starts joins that start, and Quit stops what it starts.
    private enum Phase { case idle, starting, running, stopping }
    private var phase = Phase.idle
    private var openWhenStarted = false
    private var timer: Timer?
    /// The Terminal's windows in this app (P7); the browser stays one menu item away.
    private let windows = TerminalWindows()

    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "RetisTerminalVersion") as? String ?? ""
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        item.button?.image = Self.menuIcon()
        item.button?.toolTip = product
        statusLine.isEnabled = false
        updateLine.isHidden = true
        updateLine.target = self
        menu.addItem(statusLine)
        menu.addItem(updateLine)
        menu.addItem(.separator())
        openItem = menu.addItem(withTitle: Words.open, action: #selector(openTerminal), keyEquivalent: "o")
        browserItem = menu.addItem(withTitle: Words.openInBrowser, action: #selector(openInBrowser), keyEquivalent: "")
        // A launcher, plus a check for a new Retis Terminal now rather than at the daily check. Everything else
        // (problem reports, components and their updates) is a Phema in the Terminal.
        updateItem = menu.addItem(withTitle: Words.update, action: #selector(checkUpdateNow), keyEquivalent: "")
        menu.addItem(.separator())
        quitItem = menu.addItem(withTitle: Words.quit, action: #selector(quit), keyEquivalent: "q")
        for line in [openItem, browserItem, updateItem, quitItem] { line.target = self }
        // The Terminal's language may have changed since: the menu reads it as it opens (menuNeedsUpdate).
        menu.delegate = self
        item.menu = menu
        // The Dock icon shows the whole time the app runs, so a running Terminal is never out of sight, and Quit is
        // always one click away (Alvin, 2026-12-06). Closing the last window leaves the app running; the Dock icon or
        // the menu-bar item opens the Terminal again.
        NSApp.setActivationPolicy(.regular)
        NSApp.mainMenu = terminalMenu()
        windows.unreachable = { [weak self] in self?.notAnswering() }
        if let address = DevTerminal.address {
            setStatus { "\(product) — \(address.host ?? ""):\(address.port ?? 0)" }
            windows.open(address)
            return
        }
        do {
            controller.vaultKey = try VaultKey.load()
        } catch {
            alert(Words.t("Retis Terminal 需要使用鑰匙圈", "Retis Terminal 需要使用钥匙串", "Retis Terminal needs the Keychain"),
                  Words.t("無法讀取保護您資料的金鑰。請允許 Retis Terminal 使用鑰匙圈，然後再開啟一次。",
                          "无法读取保护您数据的密钥。请允许 Retis Terminal 使用钥匙串，然后再打开一次。",
                          "It couldn't read the key that protects your data. Allow Retis Terminal to use the Keychain, then open it again."))
            NSApp.terminate(nil)
            return
        }
        // The MAS Manager starts at login from now on (no admin rights; nothing changes when it is already set up).
        controller.run(["install-login"]) { _ in }
        start(openAfter: true)
        timer = Timer.scheduledTimer(withTimeInterval: checkEvery, repeats: true) { [weak self] _ in self?.checkUpdate(force: false) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in self?.checkUpdate(force: false) }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        let changed = Words.refresh()
        relabel()
        if changed { NSApp.mainMenu = terminalMenu() }  // the Edit and Window menus too
    }

    /// The status line keeps its words, not their text, so it follows the Terminal's language.
    private func setStatus(_ words: @escaping () -> String) {
        status = words
        statusLine.title = words()
    }

    /// Every line of the menu in the language the app speaks now.
    private func relabel() {
        openItem.title = Words.open
        browserItem.title = Words.openInBrowser
        updateItem.title = Words.update
        quitItem.title = Words.quit
        statusLine.title = status()
        if let latest { updateLine.title = Words.t("有新版本 \(latest) → 下載", "有新版本 \(latest) → 下载", "New version \(latest) → Download") }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        openTerminal()  // Opening the app again opens the Terminal again.
        return false
    }

    /// The Dock icon's menu: what the menu-bar item offers (macOS adds Quit, Hide and the windows itself).
    func applicationDockMenu(_ sender: NSApplication) -> NSMenu? {
        Words.refresh()
        let dock = NSMenu()
        dock.addItem(withTitle: Words.open, action: #selector(openTerminal), keyEquivalent: "").target = self
        dock.addItem(withTitle: Words.openInBrowser, action: #selector(openInBrowser), keyEquivalent: "").target = self
        dock.addItem(withTitle: Words.update, action: #selector(checkUpdateNow), keyEquivalent: "").target = self
        return dock
    }

    /// Whether the person already answered about unsaved work for this quit.
    private var quitApproved = false

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        // Every window is asked first (⌘Q, the menu-bar or Dock Quit, logout, restart or shutdown, an installer):
        // anything unsaved gets Save, Don't Save or Cancel, and Cancel keeps everything running.
        if !quitApproved && phase != .stopping && windows.hasWindows {
            windows.confirmClose(.all, quitting: true) { [weak self] go in
                guard let self else { return }
                guard go else { NSApp.reply(toApplicationShouldTerminate: false); return }
                self.quitApproved = true
                self.windows.closeAll()
                if self.phase == .idle || self.phase == .stopping { NSApp.reply(toApplicationShouldTerminate: true); return }
                self.beginStop()
            }
            return .terminateLater
        }
        // Quit while starting stops too: the stop runs after the start in progress, and a start still queued is skipped.
        if phase == .idle || phase == .stopping { return .terminateNow }
        beginStop()
        return .terminateLater
    }

    /// Stops the Terminal; the app quits once it has (NSApp.reply in stop).
    private func beginStop() {
        phase = .stopping
        timer?.invalidate()
        setStatus { Words.stopping }
        controller.cancelStarts()
        stop(attempt: 1)
    }

    /// A start that is still running answers busy; it stops its own Terminal when it is done, and the stop is asked
    /// again. Only a confirmed stop quits; any other answer says the Terminal may still be running and offers to try
    /// again or quit anyway.
    private func stop(attempt: Int) {
        controller.run(["stop"]) { [weak self] result in
            guard let self else { return }
            if result["stopped"] as? Bool == true {
                NSApp.reply(toApplicationShouldTerminate: true)
                return
            }
            if result["busy"] as? Bool == true && attempt < stopAttempts {
                self.stop(attempt: attempt + 1)
                return
            }
            self.stopFailed(result["error"] as? String ?? "")
        }
    }

    private func stopFailed(_ detail: String) {
        setStatus { [version] in "\(product) \(version) — \(Words.stopFailed)" }
        let advice = Words.t("Retis Terminal 可能仍在執行。要再試一次，還是直接結束？",
                             "Retis Terminal 可能仍在运行。要再试一次，还是直接退出？",
                             "Retis Terminal may still be running. Try again, or quit anyway?")
        let answer = alert(Words.t("Retis Terminal 無法結束", "Retis Terminal 无法退出", "Retis Terminal couldn't stop"),
                           detail.isEmpty ? advice : detail + "\n\n" + advice, buttons: [Words.tryAgain, Words.quitAnyway])
        if answer == .alertFirstButtonReturn {
            setStatus { Words.stopping }
            stop(attempt: 1)
        } else {
            NSApp.reply(toApplicationShouldTerminate: true)
        }
    }

    private func start(openAfter: Bool) {
        openWhenStarted = openWhenStarted || openAfter
        guard phase == .idle else {
            // A start in progress opens the Terminal when it is done; its starting window comes forward meanwhile.
            if openAfter && phase == .starting { windows.showStarting() }
            return
        }
        phase = .starting
        setStatus { [version] in "\(product) \(version) — \(Words.starting)" }
        // The Terminal's window opens at once and counts the seconds until the Terminal answers (#720).
        if openWhenStarted { windows.showStarting() }
        controller.run(["start"]) { [weak self] result in
            guard let self, self.phase == .starting else { return }  // Quit meanwhile: its stop handles the rest.
            let open = self.openWhenStarted
            self.openWhenStarted = false
            if let address = result["open"] as? String, let url = URL(string: address) {
                self.phase = .running
                self.setStatus { [version = self.version] in "\(product) \(version) — \(Words.running)" }
                if open { self.windows.open(url) }
            } else {
                self.phase = .idle
                self.setStatus { [version = self.version] in "\(product) \(version) — \(Words.failed)" }
                self.windows.closeStarting()
                self.failed(result["error"] as? String ?? "")
            }
        }
    }

    private func failed(_ detail: String) {
        let answer = alert(Words.t("Retis Terminal 無法啟動", "Retis Terminal 无法启动", "Retis Terminal couldn't start"), detail,
                           buttons: [Words.tryAgain, Words.report, Words.later])
        if answer == .alertFirstButtonReturn { start(openAfter: true) }
        if answer == .alertSecondButtonReturn { saveReport() }
    }

    /// The Terminal window tried for two minutes and the Terminal still didn't answer.
    private func notAnswering() {
        let answer = alert(Words.notAnswering, Words.notAnsweringAdvice, buttons: [Words.tryAgain, Words.report, Words.later])
        if answer == .alertFirstButtonReturn { openTerminal() }
        if answer == .alertSecondButtonReturn { saveReport() }
    }

    @objc private func openTerminal() {
        if let address = DevTerminal.address { windows.open(address); return }
        guard phase == .running else { start(openAfter: true); return }
        controller.run(["address"]) { [weak self] result in
            guard let self, self.phase == .running else { return }
            if let address = result["open"] as? String, let url = URL(string: address) {
                self.windows.open(url)
            } else {
                self.phase = .idle
                self.start(openAfter: true)  // It stopped since; start it again.
            }
        }
    }

    /// The Terminal in the default browser instead, as before P7.
    @objc private func openInBrowser() {
        if let address = DevTerminal.address { NSWorkspace.shared.open(address); return }
        guard phase == .running else { start(openAfter: true); return }
        controller.run(["address"]) { [weak self] result in
            guard self?.phase == .running, let address = result["open"] as? String, let url = URL(string: address) else { return }
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func saveReport() {
        controller.run(["report"]) { [weak self] result in
            if let path = result["report"] as? String {
                NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                self?.alert(Words.t("已儲存問題報告", "已保存问题报告", "Problem report saved"),
                            Words.t("檔案：\((path as NSString).lastPathComponent)\n報告不含密碼與金鑰，附加到問題回報前請先看過內容。",
                                    "文件：\((path as NSString).lastPathComponent)\n报告不含密码和密钥，附加到问题反馈前请先查看内容。",
                                    "File: \((path as NSString).lastPathComponent)\nIt has no passwords or keys; please look it over before attaching it."))
            } else {
                self?.alert(Words.t("無法儲存問題報告", "无法保存问题报告", "Couldn't save the report"), result["error"] as? String ?? "")
            }
        }
    }

    @objc private func checkUpdateNow() { checkUpdate(force: true) }

    private func checkUpdate(force: Bool) {
        controller.run(force ? ["check-update", "--force"] : ["check-update"]) { [weak self] result in
            guard let self else { return }
            Words.refresh()
            if result["error"] is String {
                // The controller's reason is in English and already in its log: say it in the app's language.
                if force {
                    self.alert(Words.t("無法檢查更新", "无法检查更新", "Couldn't check for updates"),
                               Words.t("現在無法檢查更新。請確認網路連線，稍後再試一次。", "现在无法检查更新。请确认网络连接，稍后再试一次。",
                                       "Can't check for updates right now. Check your network and try again later."))
                }
                return
            }
            guard result["updateAvailable"] as? Bool == true, let latest = result["latest"] as? String else {
                self.updateLine.isHidden = true
                if force {
                    self.alert(Words.t("已是最新版本", "已是最新版本", "You're up to date"),
                               Words.t("Retis Terminal \(self.version) 是最新版本。", "Retis Terminal \(self.version) 已是最新版本。", "Retis Terminal \(self.version) is the latest version."))
                }
                return
            }
            self.download = (result["download"] as? String).flatMap(URL.init(string:))
            self.latest = latest
            self.updateLine.title = Words.t("有新版本 \(latest) → 下載", "有新版本 \(latest) → 下载", "New version \(latest) → Download")
            self.updateLine.isHidden = false
            if !force && !Words.chosen && !self.languageWaitOver {
                self.waitForLanguage()  // the menu's New version line is already there
                return
            }
            let required = result["required"] as? Bool == true
            let seen = UserDefaults.standard.string(forKey: "announcedVersion")
            if force || required || seen != latest {
                UserDefaults.standard.set(latest, forKey: "announcedVersion")
                var message = required
                    ? Words.t("這個版本已不再支援，請下載 \(latest)。", "此版本已不再受支持，请下载 \(latest)。", "This version is no longer supported. Please download \(latest).")
                    : Words.t("Retis Terminal \(latest) 已推出（您使用的是 \(self.version)）。", "Retis Terminal \(latest) 已发布（您使用的是 \(self.version)）。", "Retis Terminal \(latest) is available (you have \(self.version)).")
                if let notes = Self.inLanguage(result["notes"]) { message += "\n\n" + notes }
                message += "\n\n" + Words.t("按「下載」取得 .dmg，再照安裝說明安裝即可，您的資料和登入都會保留。按「稍後」只關閉這個視窗，之後可從選單列圖示的選單下載。",
                                            "点击“下载”获取 .dmg，再按安装说明安装即可，您的数据和登录都会保留。点击“稍后”只关闭此窗口，之后可从菜单栏图标的菜单下载。",
                                            "Download gets the .dmg; then install it as the install guide shows. Your data and sign-in stay. Later only closes this window; the menu bar icon's menu still offers the download.")
                // The guide is a third button: an alert's text can't hold a link.
                let guide = Self.inLanguage(result["guide"]).flatMap(URL.init(string:)).flatMap { $0.scheme == "https" ? $0 : nil }
                let buttons = guide == nil ? [Words.download, Words.later] : [Words.download, Words.later, Words.howToInstall]
                switch self.alert(Words.t("有新版本", "有新版本", "New version"), message, buttons: buttons) {
                case .alertFirstButtonReturn: self.downloadUpdate()
                case .alertThirdButtonReturn: if let guide { NSWorkspace.shared.open(guide) }
                default: break
                }
            }
        }
    }

    private func waitForLanguage() {
        guard languageWatch == nil else { return }
        var waited = 0
        languageWatch = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] timer in
            guard let self else { timer.invalidate(); return }
            Words.refresh()
            waited += 1
            guard Words.chosen || waited >= 360 else { return }
            timer.invalidate()
            self.languageWatch = nil
            self.languageWaitOver = !Words.chosen
            self.checkUpdate(force: false)
        }
    }

    /// One of the feed's {language: text} values in the app's language, else English; nil when it has none.
    private static func inLanguage(_ value: Any?) -> String? {
        guard let texts = value as? [String: Any] else { return nil }
        let text = (texts[Words.current] as? String) ?? (texts["en"] as? String)
        return text?.isEmpty == false ? text : nil
    }

    @objc private func downloadUpdate() {
        guard let download else { return }
        NSWorkspace.shared.open(download)  // The browser downloads it; nothing installs itself.
        // A browser downloads it without changing its tab, so all a person may see is the page they had open, such as the
        // old version's: the app says what is downloading and where to find it.
        guard download.pathExtension.lowercased() == "dmg" else { return }
        let answer = alert(Words.downloading(download.lastPathComponent), Words.openWhenDownloaded, buttons: [Words.ok, Words.showDownloads])
        if answer == .alertSecondButtonReturn {
            NSWorkspace.shared.open(FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0])
        }
    }

    @objc private func quit() { NSApp.terminate(nil) }

    @discardableResult
    private func alert(_ title: String, _ text: String, buttons: [String] = [Words.ok]) -> NSApplication.ModalResponse {
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        for button in buttons { alert.addButton(withTitle: button) }
        return alert.runModal()
    }

    /// The Retis Terminal mark (a chevron and three rising bars, as on the app's icon) as a template image for the menu bar.
    static func menuIcon() -> NSImage {
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { _ in
            NSColor.black.set()
            let chevron = NSBezierPath()
            chevron.move(to: NSPoint(x: 2, y: 4.5))
            chevron.line(to: NSPoint(x: 6.5, y: 9))
            chevron.line(to: NSPoint(x: 2, y: 13.5))
            chevron.lineWidth = 2.2
            chevron.lineCapStyle = .round
            chevron.lineJoinStyle = .round
            chevron.stroke()
            for rect in [NSRect(x: 8, y: 10.5, width: 2.2, height: 4), NSRect(x: 11.4, y: 7.5, width: 2.2, height: 7),
                         NSRect(x: 14.8, y: 4, width: 2.2, height: 10.5)] {
                NSBezierPath(roundedRect: rect, xRadius: 0.8, yRadius: 0.8).fill()
            }
            return true
        }
        image.isTemplate = true
        return image
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
