// Test driver only: taps given points in the running simulator app and
// photographs the screen after each. Not part of the client.
import XCTest
final class Taps: XCTestCase {
  func testTaps() throws {
    let env = ProcessInfo.processInfo.environment
    let app = XCUIApplication(bundleIdentifier: env["APP"]!)
    if env["LAUNCH"] != nil { app.launchArguments = env["LAUNCH"]!.split(separator: " ").map(String.init); app.launch() } else { app.activate() }
    sleep(UInt32(env["WAIT"] ?? "8")!)
    func shot(_ i: Int) throws {
      try XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: "\(env["OUT"]!)-\(i).png"))
    }
    try shot(0)
    for (i, p) in env["TAPS"]!.split(separator: ";").enumerated() {
      let q = p.split(separator: ",").map { Double($0)! }
      app.coordinate(withNormalizedOffset: CGVector(dx: q[0], dy: q[1])).tap()
      usleep(900_000)
      try shot(i + 1)
    }
  }
}
