import Cocoa
import FlutterMacOS

class MainFlutterWindow: NSWindow {
  override func awakeFromNib() {
    let flutterViewController = FlutterViewController()
    let windowFrame = self.frame
    self.contentViewController = flutterViewController
    self.title = "EmTrack Migration"
    self.minSize = NSSize(width: 1020, height: 680)
    self.setFrame(
      NSRect(x: windowFrame.origin.x, y: windowFrame.origin.y, width: 1280, height: 820),
      display: true
    )

    RegisterGeneratedPlugins(registry: flutterViewController)

    super.awakeFromNib()
  }
}
