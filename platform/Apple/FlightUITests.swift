import XCTest

final class FlightUITests: XCTestCase {
  #if os(visionOS)
    @MainActor
    func testImmersionAndReentry() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchArguments = ["--vr-test", "--seek", "115"]
      app.launch()
      let enter = app.buttons["EnterCockpit"]
      XCTAssertTrue(enter.waitForExistence(timeout: 30))
      for route in ["Route-3", "Route-1"] {
        if route == "Route-1" { app.buttons["StartMode"].tap() }
        app.buttons[route].tap()
        enter.tap()
        XCTAssertTrue(enter.waitForNonExistence(timeout: 12))
        XCTAssertTrue(enter.waitForExistence(timeout: 30))
        XCTAssertTrue(enter.isEnabled)
      }
      app.terminate()
    }
  #else
    @MainActor
    func testThumbControls() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchArguments = ["--preset", "1", "--seek", "488", "--freeze", "--ui-test"]
      app.launch()
      let pads = app.descendants(matching: .any)
      let stick = pads["Stick"]
      let rudder = pads["Rudder"]
      let power = pads["Throttle"]
      let brake = pads["Brake"]
      let handle = app.buttons["Control"]
      XCTAssertTrue(stick.waitForExistence(timeout: 30))
      let controls = [
        stick, rudder, power, brake, app.buttons["Gear"], handle, app.buttons["Camera"],
        app.buttons["暂停或继续"],
      ]
      let window = app.windows.firstMatch.frame
      // XCUIApplication.frame can be portrait on Duo even with a landscape UIWindow.
      XCTAssertGreaterThan(window.width, window.height)
      // Duo's outer camera remains visible in the corner on a cold launch.
      // Check the simulated hardware mask in points, not the smaller safe frame.
      if abs(window.width - 678) < 1 && abs(window.height - 466) < 1 {
        let cameraLeft = XCUIDevice.shared.orientation != .landscapeLeft
        let lens = CGRect(
          x: cameraLeft ? 30 : window.width - 66, y: cameraLeft ? 30 : window.height - 66,
          width: 36, height: 36)
        for item in controls + [app.buttons["飞行场景"]] {
          XCTAssertFalse(item.frame.intersects(lens), "Camera covers \(item.identifier)")
        }
      }
      for (i, button) in controls.enumerated() {
        print("Touch region", button.identifier, button.frame)
        XCTAssertTrue(button.isHittable, button.identifier)
        XCTAssertGreaterThanOrEqual(
          min(button.frame.width, button.frame.height), 43.9, button.identifier)
        XCTAssertTrue(window.insetBy(dx: -1, dy: -1).contains(button.frame), button.identifier)
        for other in controls.prefix(i) {
          XCTAssertFalse(button.frame.insetBy(dx: 1, dy: 1).intersects(other.frame))
        }
      }
      func drag(_ target: XCUIElement, _ x: CGFloat, _ y: CGFloat) {
        let start = target.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let end = target.coordinate(withNormalizedOffset: CGVector(dx: x, dy: y))
        start.press(
          forDuration: 0.12, thenDragTo: end, withVelocity: .slow, thenHoldForDuration: 0.16)
      }
      stick.tap()
      XCTAssertEqual(handle.value as? String, "回放")
      drag(stick, 0.18, 0.78)
      XCTAssertEqual(handle.value as? String, "ARCADE+")
      XCTAssertEqual(stick.value as? String, "中立")
      drag(rudder, 0.89, 0.5)
      XCTAssertEqual(rudder.value as? String, "中立")
      brake.press(forDuration: 0.24)
      XCTAssertEqual(brake.value as? String, "松开")
      drag(power, 0.5, 0.17)
      let wasLeft = stick.frame.midX < power.frame.midX
      for flip in [true, false] {
        app.buttons["DisplayMenu"].tap()
        let menu = app.buttons["TouchMenu"]
        XCTAssertTrue(menu.waitForExistence(timeout: 5))
        menu.tap()
        let wantLeft = flip != wasLeft
        let swap = app.buttons[wantLeft ? "改用左手摇杆" : "改用右手摇杆"]
        XCTAssertTrue(swap.waitForExistence(timeout: 5))
        swap.tap()
        XCTAssertEqual(stick.frame.midX < power.frame.midX, wantLeft)
      }
      app.terminate()
    }

    @MainActor
    func testCameraAndControls() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchArguments = ["--preset", "1", "--seek", "430", "--freeze", "--ui-test"]
      app.launch()
      let camera = app.buttons["Camera"]
      let hand = app.buttons["Control"]
      let gear = app.buttons["Gear"]
      XCTAssertTrue(camera.waitForExistence(timeout: 30))
      func expect(_ view: XCUIElement, _ title: String) {
        let check = XCTNSPredicateExpectation(
          predicate: NSPredicate(format: "value == %@", title), object: view)
        XCTAssertEqual(XCTWaiter.wait(for: [check], timeout: 12), .completed, view.debugDescription)
      }
      let menu = app.buttons["DisplayMenu"]
      expect(menu, "均衡")
      for name in ["精细", "省电", "均衡"] {
        menu.tap()
        let detail = app.buttons["DetailMenu"]
        XCTAssertTrue(detail.waitForExistence(timeout: 4))
        detail.tap()
        // iOS bridges nested SwiftUI menus to buttons by their visible titles.
        let option = app.buttons[name]
        XCTAssertTrue(option.waitForExistence(timeout: 4))
        option.tap()
        expect(menu, name)
      }
      expect(camera, "座舱")
      camera.tap()
      expect(camera, "跟随")
      camera.tap()
      expect(camera, "座舱")
      expect(hand, "回放")
      hand.tap()
      expect(hand, "ARCADE+")
      expect(gear, "Up")
      // A queued command becomes effective on the first resumed physics step.
      gear.tap()
      app.buttons["暂停或继续"].tap()
      expect(gear, "Down")
      let routes = app.buttons["飞行场景"]
      routes.tap()
      let coast = app.buttons["滨海城区"]
      XCTAssertTrue(coast.waitForExistence(timeout: 6))
      coast.tap()
      expect(routes, "滨海城区")
      expect(camera, "跟随")
      expect(hand, "回放")
      app.terminate()
    }
  #endif
}
