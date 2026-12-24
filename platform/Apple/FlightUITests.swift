import XCTest

final class FlightUITests: XCTestCase {
  @MainActor
  func testCameraAndControls() {
    continueAfterFailure = false
    let app = XCUIApplication()
    app.launchArguments = ["--preset", "1", "--seek", "430", "--freeze"]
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
    app.terminate()
  }
}
