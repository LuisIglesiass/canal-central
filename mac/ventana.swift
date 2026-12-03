// Ventana propia de Canal Central en Mac: icono y ventana de app, sin navegador.
// Arranca el servidor (lanzador.py --arrancar) y muestra http://localhost:8770.
// Si cambias este archivo, recompila con: bash mac/compilar.sh   y vuelve a ejecutar crear_accesos.py
import Cocoa
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    var window: NSWindow!
    var web: WKWebView!
    let port = ProcessInfo.processInfo.environment["CANAL_CENTRAL_PUERTO"] ?? "8770"
    var home: URL { URL(string: "http://localhost:\(port)/")! }
    lazy var folder: String = {
        let file = Bundle.main.url(forResource: "carpeta", withExtension: "txt")
        let text = file.flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? ""
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }()

    func applicationDidFinishLaunching(_ note: Notification) {
        buildMenu()
        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = []
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1360, height: 880),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Canal Central"
        window.minSize = NSSize(width: 900, height: 600)
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("principal")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        message("Abriendo Canal Central…")
        start()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }

    // Al volver a la app: si estaba apagada o falló, se arranca de nuevo
    func applicationDidBecomeActive(_ note: Notification) {
        web?.evaluateJavaScript("!!document.querySelector('.cover-screen') && !document.querySelector('.cover-screen .spin')") { value, _ in
            if value as? Bool == true { self.start() }
        }
    }

    func start() {
        DispatchQueue.global().async {
            let task = Process()
            task.executableURL = URL(fileURLWithPath: self.folder + "/.venv/bin/python")
            task.arguments = ["lanzador.py", "--arrancar"]
            task.currentDirectoryURL = URL(fileURLWithPath: self.folder)
            var env = ProcessInfo.processInfo.environment
            env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + (env["PATH"] ?? "/usr/bin:/bin")
            task.environment = env
            var ok = false
            do {
                try task.run()
                task.waitUntilExit()
                ok = task.terminationStatus == 0
            } catch {}
            DispatchQueue.main.async {
                if ok { self.web.load(URLRequest(url: self.home)) }
                else { self.message("Canal Central no ha podido arrancar. Vuelve a ejecutar Instalar.command o mira datos/registro.log.") }
            }
        }
    }

    func message(_ text: String) {
        web.loadHTMLString("""
        <meta charset="utf-8"><body style="background:#101014;color:#e9e9f0;font:16px -apple-system;display:grid;place-items:center;height:100vh;margin:0">
        <p style="max-width:520px;text-align:center">\(text)</p></body>
        """, baseURL: nil)
    }

    // Enlaces externos: en el navegador de siempre
    private func isLocal(_ url: URL) -> Bool { url.host == "localhost" || url.host == "127.0.0.1" || url.scheme == "about" }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = action.request.url, action.targetFrame?.isMainFrame == true, !isLocal(url) {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
        } else {
            decisionHandler(.allow)
        }
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { NSWorkspace.shared.open(url) }
        return nil
    }

    // Avisos, confirmaciones y selector de archivos (WebKit no los muestra solo)
    private func alert(_ text: String, cancel: Bool) -> Bool {
        let box = NSAlert()
        box.messageText = "Canal Central"
        box.informativeText = text
        box.addButton(withTitle: "Aceptar")
        if cancel { box.addButton(withTitle: "Cancelar") }
        return box.runModal() == .alertFirstButtonReturn
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage text: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        _ = alert(text, cancel: false)
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage text: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        completionHandler(alert(text, cancel: true))
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        completionHandler(panel.runModal() == .OK ? panel.urls : nil)
    }

    // Menú: sin él no funcionan ⌘C, ⌘V, ⌘Q...
    func buildMenu() {
        let main = NSMenu()
        func menu(_ title: String, _ items: [(String, Selector?, String)]) {
            let holder = NSMenuItem()
            let sub = NSMenu(title: title)
            for (name, action, key) in items {
                if name == "-" { sub.addItem(.separator()) } else { sub.addItem(withTitle: name, action: action, keyEquivalent: key) }
            }
            holder.submenu = sub
            main.addItem(holder)
        }
        menu("Canal Central", [("Ocultar Canal Central", #selector(NSApplication.hide(_:)), "h"), ("-", nil, ""),
                               ("Salir de Canal Central", #selector(NSApplication.terminate(_:)), "q")])
        menu("Edición", [("Deshacer", Selector(("undo:")), "z"), ("Rehacer", Selector(("redo:")), "Z"), ("-", nil, ""),
                         ("Cortar", #selector(NSText.cut(_:)), "x"), ("Copiar", #selector(NSText.copy(_:)), "c"),
                         ("Pegar", #selector(NSText.paste(_:)), "v"), ("Seleccionar todo", #selector(NSText.selectAll(_:)), "a")])
        menu("Vista", [("Recargar", #selector(WKWebView.reload(_:)), "r")])
        menu("Ventana", [("Minimizar", #selector(NSWindow.performMiniaturize(_:)), "m"), ("Cerrar", #selector(NSWindow.performClose(_:)), "w")])
        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
