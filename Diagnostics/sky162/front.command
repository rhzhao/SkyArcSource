import AppKit
let app = NSWorkspace.shared.runningApplications.first { $0.bundleIdentifier == "org.skyarc.flightlab.apple" }
print(app?.activate(options: [.activateAllWindows]) as Any)
