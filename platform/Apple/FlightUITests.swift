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
