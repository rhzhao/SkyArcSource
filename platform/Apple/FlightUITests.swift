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
    func testAtlasNotes() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchEnvironment["ATLAS_NOTES_TEST_ID"] = UUID().uuidString
      app.launch()
      let menu = app.buttons["地图标注"]
      XCTAssertTrue(menu.waitForExistence(timeout: 30))
      func start(_ name: String) {
        menu.tap()
        let tool = app.buttons[name]
        XCTAssertTrue(tool.waitForExistence(timeout: 8))
        let enabled = expectation(for: NSPredicate(format:"enabled == true"), evaluatedWith: tool)
        wait(for: [enabled], timeout: 20)
        tool.tap()
      }
      func point(_ x: CGFloat, _ y: CGFloat) -> XCUICoordinate {
        app.coordinate(withNormalizedOffset: CGVector(dx:x,dy:y))
      }
      start("落针")
      point(0.64,0.46).tap()
      let editor = app.textViews.firstMatch
      XCTAssertTrue(editor.waitForExistence(timeout: 8))
      editor.tap()
      editor.typeText("Lake A")
      app.buttons["完成"].firstMatch.tap()
      start("圈选")
      point(0.36,0.45).press(forDuration:0.15,thenDragTo:point(0.49,0.56))
      XCTAssertTrue(editor.waitForExistence(timeout: 8))
      editor.tap()
      editor.typeText("District B")
      app.buttons["完成"].firstMatch.tap()
      app.terminate()
      app.launch()
      XCTAssertTrue(menu.waitForExistence(timeout: 20))
      menu.tap()
      XCTAssertTrue(app.staticTexts["Lake A"].exists || app.buttons.matching(NSPredicate(format:"label CONTAINS 'Lake A'")).firstMatch.exists)
      XCTAssertTrue(app.staticTexts["District B"].exists || app.buttons.matching(NSPredicate(format:"label CONTAINS 'District B'")).firstMatch.exists)
      app.buttons["一起导出 · JSON"].tap()
      XCTAssertTrue(app.navigationBars.firstMatch.waitForExistence(timeout:8) || app.sheets.firstMatch.exists)
    }
    @MainActor
    func testCustomFlightMenus() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchArguments = ["--preset","14","--seek","920","--freeze","--ui-test"]
      app.launch()
      let scene = app.buttons["ScenePicker"]
      let more = app.buttons["DisplayMenu"]
      XCTAssertTrue(scene.waitForExistence(timeout: 45))
      for (i, name) in [(1,"黄昏"),(3,"落日"),(2,"夜晚"),(0,"白天")] {
        more.tap()
        let period = app.buttons["TimeOfDay-\(i)"]
        XCTAssertTrue(period.waitForExistence(timeout: 4))
        XCTAssertGreaterThanOrEqual(period.frame.height, 44)
        period.tap()
        let loaded = XCTNSPredicateExpectation(
          predicate: NSPredicate(format: "label == %@", "飞行场景 · " + name), object: scene)
        XCTAssertEqual(XCTWaiter.wait(for: [loaded], timeout: 40), .completed)
        XCTAssertEqual(scene.value as? String, "滨海城区")
      }
      more.tap()
      app.buttons["DetailMenu"].tap()
      app.buttons["原生"].tap()
      XCTAssertEqual(more.value as? String, "原生")
      scene.tap()
      app.buttons["机场与山海"].tap()
      app.buttons["航站楼"].tap()
      let changed = XCTNSPredicateExpectation(
        predicate: NSPredicate(format: "value == %@", "航站楼"), object: scene)
      XCTAssertEqual(XCTWaiter.wait(for: [changed], timeout: 12), .completed)
      more.tap()
      app.buttons["DismissPanel"].tap()
      XCTAssertTrue(scene.isHittable)
      app.terminate()
    }

    @MainActor
    func testQuadFlight() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launch()
      let quad = app.buttons["Vehicle-Quad"]
      XCTAssertTrue(quad.waitForExistence(timeout: 15))
      quad.tap()
      XCTAssertTrue(quad.isSelected)
      XCTAssertFalse(app.buttons["Route-12"].exists)
      app.buttons["Route-16"].tap()
      app.buttons["Depart"].tap()
      let pads = app.descendants(matching: .any)
      let left = pads["LiftYaw"], right = pads["Travel"]
      XCTAssertTrue(left.waitForExistence(timeout: 45))
      XCTAssertTrue(right.exists)
      XCTAssertFalse(pads["Throttle"].exists)
      XCTAssertLessThan(left.frame.midX, right.frame.midX)
      let height = app.staticTexts["QuadHeight"]
      XCTAssertTrue(height.waitForExistence(timeout: 4))
      XCTAssertEqual(height.label, "1 m")
      left.coordinate(withNormalizedOffset: CGVector(dx: 0.5,dy: 0.14)).press(forDuration: 1.2)
      XCTAssertNotEqual(height.label, "1 m")
      right.coordinate(withNormalizedOffset: CGVector(dx: 0.6,dy: 0.14)).press(forDuration: 0.8)
      let camera = app.buttons["Camera"]
      camera.tap()
      XCTAssertEqual(camera.value as? String, "云台")
      app.buttons["ScenePicker"].tap()
      app.buttons["TimeOfDay-2"].tap()
      let night = NSPredicate(format: "label CONTAINS %@", "夜晚")
      XCTAssertTrue(app.buttons.matching(night).firstMatch.waitForExistence(timeout:45))
      XCTAssertEqual(camera.value as? String, "云台")
      XCTAssertTrue(left.exists)
      app.buttons["ScenePicker"].tap()
      app.buttons["ReturnHome"].tap()
      XCTAssertTrue(app.buttons["Vehicle-Jet"].waitForExistence(timeout: 10))
      app.terminate()
    }

    @MainActor
    func testDeparture() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchArguments = ["--freeze","--studio-ui"]
      app.launch()
      let start = app.buttons["Depart"]
      XCTAssertTrue(start.waitForExistence(timeout: 15))
      XCTAssertFalse(app.buttons["Route-14"].exists)
      app.buttons["Route-16"].tap()
      app.buttons["Time-3"].tap()
      app.buttons["DepartureStudio"].tap()
      let exit = app.buttons["StudioExit"].firstMatch
      XCTAssertTrue(exit.waitForExistence(timeout: 30))
      exit.tap()
      XCTAssertTrue(start.waitForExistence(timeout: 10))
      XCTAssertTrue(app.buttons["Route-16"].isSelected)
      XCTAssertTrue(app.buttons["Time-3"].isSelected)
      for (route, name, period) in [(16,"冷启动",2),(1,"掠海",3)] {
        app.buttons["Route-\(route)"].tap()
        app.buttons["Time-\(period)"].tap()
        XCTAssertFalse(app.buttons["Camera"].exists)
        start.tap()
        let selection = app.buttons["ScenePicker"]
        XCTAssertTrue(selection.waitForExistence(timeout: 45))
        XCTAssertEqual(selection.value as? String, name)
        XCTAssertEqual(selection.label, "飞行场景 · " + ["白天","黄昏","夜晚","落日"][period])
        selection.tap()
        XCTAssertTrue(app.buttons["ReturnHome"].waitForExistence(timeout:5))
        app.buttons["ReturnHome"].tap()
        XCTAssertTrue(start.waitForExistence(timeout: 10))
      }
      app.terminate()
    }

    @MainActor
    func testStudio() {
      continueAfterFailure = false
      let app = XCUIApplication()
      app.launchArguments = ["--studio-ui", "--freeze","--ui-test"]
      app.launch()
      let more = app.buttons["DisplayMenu"]
      XCTAssertTrue(more.waitForExistence(timeout:40))
      more.tap()
      let editor = app.buttons["StudioEntry"]
      XCTAssertTrue(editor.waitForExistence(timeout:8))
      editor.tap()
      let tools=app.buttons["StudioTools"]
      XCTAssertTrue(tools.waitForExistence(timeout:30))
      let w=app.windows.firstMatch
      let p=w.coordinate(withNormalizedOffset: CGVector(dx:0.5,dy:0.5))
      p.tap()
      app.buttons["平移"].firstMatch.tap()
      p.press(forDuration:0.1,thenDragTo:p.withOffset(CGVector(dx:60,dy:22)))
      app.buttons["抬升"].firstMatch.tap()
      p.press(forDuration:0.1,thenDragTo:p.withOffset(CGVector(dx:55,dy:20)))
      XCTAssertTrue(app.staticTexts.matching(NSPredicate(format:"label CONTAINS %@", "已修改")).firstMatch.waitForExistence(timeout:10))
      app.buttons["撤销"].firstMatch.tap()
      tools.tap()
      let sample=app.buttons["西湾示例"].firstMatch
      XCTAssertTrue(sample.waitForExistence(timeout:10))
      if !sample.isHittable {app.swipeUp()}
      sample.tap()
      app.buttons["规划"].firstMatch.tap()
      let plan = app.buttons["自动规划并整合地形"].firstMatch
      if !plan.isHittable { app.swipeUp() }
      plan.tap()
      let clear = app.buttons["ClearAllPlans"].firstMatch
      XCTAssertTrue(clear.waitForExistence(timeout: 10))
      if !clear.isHittable { app.swipeUp() }
      XCTAssertTrue(clear.isEnabled)
      clear.tap()
      let cleared = app.staticTexts.matching(NSPredicate(format:"label CONTAINS %@", "保留 1 个圈选区域")).firstMatch
      XCTAssertTrue(cleared.waitForExistence(timeout:10))
      XCTAssertFalse(clear.isEnabled)
      XCTAssertTrue(plan.isEnabled)
      XCTAssertTrue(app.buttons["导出全部 JSON"].firstMatch.exists)
      app.buttons["回到地图"].firstMatch.tap()
      app.buttons["StudioExit"].firstMatch.tap()
      XCTAssertTrue(app.descendants(matching:.any)["Stick"].waitForExistence(timeout:30))
    }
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
        for item in controls + [app.buttons["ScenePicker"]] {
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
      XCTAssertEqual(rudder.frame.midX < window.midX, power.frame.midX < window.midX)
      XCTAssertGreaterThan(stick.frame.width, window.width * 0.32)
      XCTAssertGreaterThan(stick.frame.height, window.height * 0.47)
      for pt in [CGVector(dx: 0.14, dy: 0.18), CGVector(dx: 0.84, dy: 0.85)] {
        stick.coordinate(withNormalizedOffset: pt).press(forDuration: 0.2)
        XCTAssertEqual(stick.value as? String, "中立")
        XCTAssertEqual(handle.value as? String, "回放")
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
        XCTAssertEqual(rudder.frame.midX < window.midX, !wantLeft)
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
      for name in ["原生", "省电", "均衡"] {
        menu.tap()
        let detail = app.buttons["DetailMenu"]
        XCTAssertTrue(detail.waitForExistence(timeout: 4))
        detail.tap()
        let option = app.buttons[name]
        XCTAssertTrue(option.waitForExistence(timeout: 4))
        option.tap()
        expect(menu, name)
      }
      expect(camera, "座舱")
      camera.tap()
      expect(camera, "跟踪")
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
      let routes = app.buttons["ScenePicker"]
      routes.tap()
      let coast = app.buttons["滨海城区"]
      XCTAssertTrue(coast.waitForExistence(timeout: 6))
      coast.tap()
      expect(routes, "滨海城区")
      for name in ["南部海湾", "冷启动"] {
        app.buttons["暂停或继续"].tap()
        routes.tap()
        let option = app.buttons[name]
        XCTAssertTrue(option.waitForExistence(timeout: 6))
        option.tap()
        expect(routes, name)
      }
      app.buttons["暂停或继续"].tap()
      for name in ["海雾", "关闭场景光追与反射", "阵风", "开启场景光追与反射", "晴朗"] {
        menu.tap()
        let environment = app.buttons["WeatherMenu"]
        XCTAssertTrue(environment.waitForExistence(timeout: 5))
        environment.tap()
        let option = app.buttons[name]
        XCTAssertTrue(option.waitForExistence(timeout: 6))
        option.tap()
      }
      expect(camera, "跟踪")
      expect(hand, "回放")
      routes.tap()
      app.buttons["机场与山海"].tap()
      app.buttons["高山湖"].tap()
      expect(routes, "高山湖")
      // Hold a fixed simulation tick while XCTest waits for menu animations.
      // A running replay continuously publishes new speed and altitude labels.
      app.buttons["暂停或继续"].tap()
      for spot in ["缆车", "返回跟踪视角"] {
        menu.tap()
        let viewpoints = app.buttons["ViewpointMenu"]
        XCTAssertTrue(viewpoints.waitForExistence(timeout: 5))
        viewpoints.tap()
        XCTAssertTrue(app.buttons[spot].waitForExistence(timeout: 5))
        app.buttons[spot].tap()
        expect(camera, spot == "缆车" ? spot : "跟踪")
      }
      app.buttons["暂停或继续"].tap()
      expect(camera, "跟踪")
      app.terminate()
    }
  #endif
}
