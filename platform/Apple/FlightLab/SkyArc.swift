#if os(iOS)
import SwiftUI

private let sea = Color(red: 0.39, green: 0.99, blue: 0.84)
private let dark = Color(red: 0.012, green: 0.057, blue: 0.095)
private let routes: [(UInt32, String, String)] = [
  (1, "掠海", "water.waves"), (2, "跑道起飞", "airplane.departure"), (3, "进近着陆", "airplane.arrival"),
  (12, "跨音速", "wind"), (13, "翼尖涡流", "tornado"), (5, "海岸线", "map"), (11, "穿云", "cloud"),
  (14, "滨海城区", "building.2"), (4, "爬升", "arrow.up.right"),
]
extension View {
  fileprivate func instrument(_ radius: CGFloat = 22) -> some View {
    self.foregroundStyle(.white)
      .background(
        dark.opacity(0.78), in: RoundedRectangle(cornerRadius: radius, style: .continuous)
      )
      .overlay(
        RoundedRectangle(cornerRadius: radius, style: .continuous).strokeBorder(
          .white.opacity(0.21), lineWidth: 0.8))
  }
}
@main struct SkyArc: App {
  var body: some Scene {
    WindowGroup { FlightScreen().preferredColorScheme(.dark) }
  }
}
struct FlightScreen: View {
  @StateObject private var deck = Deck()
  @Environment(\.scenePhase) private var phase
  @State private var clear = false
  @AppStorage("skyarc.leftStick") private var leftStick = false
  @AppStorage("skyarc.largeControls") private var largeControls = false
  @State private var resetToken = 0
  @State private var tip = CGSize.zero
  @State private var yaw: CGFloat = 0
  @State private var braking = false
  @State private var throttle: CGFloat?
  private var data: ArcInfo { deck.info }
  private func on(_ bit: UInt32) -> Bool { data.pressed & bit != 0 }
  private var seated: Bool { data.camera == 7 }
  private var scene: String { routes.first { $0.0 == max(data.preset, 1) }?.1 ?? "飞行" }
  private var handle: String { on(1) ? ["ARCADE+", "SIM", "WEB"][Int(data.mode)] : "回放" }
  private var size: CGFloat {
    46
  }
  func icon(_ name: String, _ label: String, _ lit: Bool = false, _ action: @escaping () -> Void)
    -> some View
  {
    Button(action: action) {
      Image(systemName: name).font(.system(size: size * 0.39, weight: .semibold))
        .frame(width: size, height: size).contentShape(Rectangle()).foregroundStyle(
          lit ? sea : Color.white)
    }.accessibilityLabel(label)
  }
  func item(_ symbol: String, _ text: String) -> some View {
    Label(text, systemImage: symbol).font(.system(size: size * 0.32, weight: .semibold))
      .fixedSize()
      .padding(.horizontal, 14).frame(height: size).contentShape(Rectangle())
  }
  // Instrument shortcuts remain accessible on small screens.
  @ViewBuilder private var panelActions: some View {
    Button {
      deck.action(4096)
    } label: {
      Label(["航图 7 km", "航图 3 km", "航图 15 km"][Int(data.pages & 3)], systemImage: "map")
    }
    Button {
      deck.action(8192)
    } label: {
      Label(data.pages & 4 == 0 ? "飞行数据" : "姿态仪", systemImage: "gauge.with.dots.needle.50percent")
    }
    Button {
      deck.action(16384)
    } label: {
      Label(data.pages & 8 == 0 ? "油箱分布" : "发动机", systemImage: "fuelpump")
    }
  }

  func toolbar(_ layout: TouchLayout) -> some View {
    HStack(spacing: 10) {
      if !clear {
        HStack(spacing: 0) {
          Menu {
            ForEach(routes, id: \.0) { pair in
              Button {
                deck.choose(pair.0)
              } label: {
                Label(pair.1, systemImage: pair.2)
              }
            }
            Divider()
            Button("从头播放") { deck.choose(max(1, data.preset)) }
          } label: {
            HStack(spacing: 6) {
              Image(systemName: "airplane").rotationEffect(.degrees(-32)).foregroundStyle(sea)
              if !layout.compact { Text(scene) }
              Image(systemName: "chevron.down").font(.caption2)
            }.font(.system(size: size * 0.34, weight: .bold)).padding(.horizontal, 14).frame(
              height: size)
          }.accessibilityLabel("飞行场景").accessibilityValue(scene)
          Divider().frame(height: 18)
          Button {
            if on(1) { deck.action(64) } else { deck.action(8) }
          } label: {
            Text(layout.slim && on(1) ? "手动" : handle).font(
              .system(size: size * 0.295, weight: .semibold, design: .monospaced)
            )
            .foregroundStyle(sea).padding(.horizontal, 13).frame(height: size).contentShape(
              Rectangle())
          }.accessibilityLabel("接管或切换手感").accessibilityValue(handle).accessibilityIdentifier(
            "Control")
          icon(on(2) ? "play.fill" : "pause.fill", "暂停或继续", on(2)) { deck.action(2) }
        }.instrument(size / 2)
        Spacer(minLength: 2)
        HStack(spacing: 0) {
          Button {
            deck.action(1)
          } label: {
            if layout.compact {
              Image(systemName: seated ? "viewfinder" : "airplane").frame(
                width: size, height: size
              ).contentShape(Rectangle())
            } else {
              item(seated ? "viewfinder" : "airplane", seated ? "座舱" : "跟随")
            }
          }
          .accessibilityLabel("内外视角").accessibilityValue(seated ? "座舱" : "跟随")
          .accessibilityIdentifier("Camera")
          Divider().frame(height: 18)
          if !layout.slim {
            icon(seated ? "gauge.with.dots.needle.50percent" : "camera.rotate", "仪表特写或切换跟随镜头") {
              deck.action(seated ? 512 : 256)
            }
          }
          if !layout.compact { icon("scope", "回正视线") { deck.action(32) } }
          Menu {
            if layout.compact {
              Button("回正视线") { deck.action(32) }
            }
            if layout.slim && seated {
              Button("仪表特写") { deck.action(512) }
            }
            Menu {
              Button(leftStick ? "改用右手摇杆" : "改用左手摇杆") { leftStick.toggle() }
              Button(largeControls ? "标准摇杆" : "加大摇杆") { largeControls.toggle() }
            } label: {
              Label("触控 · " + (leftStick ? "左手" : "右手"), systemImage: "hand.draw")
            }
            .accessibilityIdentifier("TouchMenu")
            if seated {
              panelActions
              Divider()
            }
            Button(on(4) ? "切换至黄昏" : "切换至白天") { deck.action(16) }
            Button(on(8) ? "仪表增亮" : "仪表调暗") { deck.action(128) }
            Menu {
              ForEach(DetailLevel.allCases, id: \.self) { level in
                Button {
                  deck.quality = level
                } label: {
                  Label(
                    level.rawValue,
                    systemImage: deck.quality == level ? "checkmark.circle.fill" : "circle")
                }.accessibilityIdentifier("Quality-\(Int(level.pixels))")
              }
            } label: {
              Label("画质 · \(deck.quality.rawValue)", systemImage: "display")
            }.accessibilityIdentifier("DetailMenu")
            Button("切换跟随镜头") { deck.action(256) }
            Button("重播当前场景") { deck.choose(max(1, data.preset)) }
          } label: {
            Image(systemName: "ellipsis").frame(width: size, height: size).contentShape(
              Rectangle())
          }
          .accessibilityLabel("显示与回放").accessibilityIdentifier("DisplayMenu").accessibilityValue(
            deck.quality.rawValue)
        }.instrument(size / 2)
      } else {
        Spacer()
      }
      icon(clear ? "eye.slash" : "eye", "隐藏或显示控件") {
        releaseControls()
        clear.toggle()
      }.instrument(size / 2)
        .opacity(
          clear ? 0.55 : 1)
    }.fixedSize(horizontal: false, vertical: true)
  }
  private func releaseControls() {
    deck.neutral()
    tip = .zero
    yaw = 0
    throttle = nil
    braking = false
    resetToken &+= 1
  }

  func stick(_ d: CGFloat) -> some View {
    ZStack {
      Circle().fill(dark.opacity(0.42))
        .overlay(Circle().stroke(.white.opacity(0.49), lineWidth: 1))
      Circle().stroke(.white.opacity(0.32), style: StrokeStyle(lineWidth: 1, dash: [2, 5]))
        .padding(10)
      ForEach(0..<4) { i in
        Capsule().fill(.white.opacity(0.68)).frame(width: 2, height: 10).offset(y: 9 - d / 2)
          .rotationEffect(.degrees(Double(i) * 90))
      }
      Circle().stroke(.white.opacity(0.36), lineWidth: 1).frame(width: 10, height: 10)
      Circle().fill(sea.opacity(tip == .zero ? 0.23 : 0.44))
        .overlay(Circle().stroke(sea, lineWidth: 1.3))
        .frame(width: max(44, d * 0.38), height: max(44, d * 0.38))
        .overlay(Circle().fill(sea).frame(width: 7, height: 7)).offset(tip)
    }.frame(width: d, height: d)
      .overlay(
        FingerArea(identifier: "Stick", label: "飞行摇杆", value: tip == .zero ? "中立" : "操纵中") {
          event in
          let v = event.ended ? .zero : TouchResponse.stick(event.point, diameter: d)
          tip = CGSize(width: v.width * d * 0.31, height: v.height * d * 0.31)
          // A centre tap or a cancelled contact must not take over a replay.
          if v != .zero {
            deck.stick(Float(v.width), Float(v.height))
          } else {
            deck.input.pitch = 0
            deck.input.roll = 0
          }
        }.id(resetToken))
  }
  func pedals(_ w: CGFloat) -> some View {
    ZStack {
      HStack {
        Image(systemName: "chevron.left")
        Spacer()
        Image(systemName: "chevron.right")
      }.font(.system(size: 11, weight: .semibold)).padding(.horizontal, 11)
      Capsule().fill(.white.opacity(0.24)).frame(width: w * 0.56, height: 3)
      Capsule().fill(sea).frame(width: 21, height: 8).offset(x: yaw * w * 0.28)
    }.frame(width: w, height: size).instrument()
      .overlay(
        FingerArea(identifier: "Rudder", label: "方向舵", value: yaw == 0 ? "中立" : "操纵中") { event in
          yaw = event.ended ? 0 : TouchResponse.yaw(event.point.x, width: w)
          if yaw != 0 { deck.action(8) }
          deck.input.yaw = Float(yaw)
        }.id(resetToken))
  }
  func power(_ h: CGFloat) -> some View {
    let value = throttle ?? CGFloat(data.throttle)
    let level = min(1, max(0, value / 1.2))
    let hot = value > 1.001
    return VStack(spacing: 4) {
      Text("\(Int(round(value*100)))%")
        .font(.system(size: 14, weight: .bold, design: .monospaced)).foregroundStyle(
          hot ? .orange : sea)
      ZStack(alignment: .bottom) {
        Capsule().fill(.white.opacity(0.22)).frame(width: 4)
        Capsule().fill(hot ? .orange : sea).frame(width: 4, height: h * level)
        Rectangle().fill(.orange).frame(width: 27, height: 2).offset(y: -h * 5 / 6)
        Capsule().fill(.white).frame(width: 31, height: 8).offset(y: 4 - h * level)
      }.frame(width: 58, height: h)
        .overlay(
          FingerArea(identifier: "Throttle", label: "推力", value: "\(Int(round(value*100)))%") {
            event in
            if event.ended {
              throttle = nil
              return
            }
            let next = TouchResponse.power(event.point.y, height: h)
            if let previous = throttle, previous != 1 && next == 1 {
              UISelectionFeedbackGenerator().selectionChanged()
            }
            throttle = next
            deck.input.throttle = Float(next)
          }.id(resetToken))
      Text(hot ? "加力" : "THR").font(.system(size: 10, weight: .bold, design: .rounded))
        .foregroundStyle(hot ? Color.orange : Color.white).padding(.top, 4)
    }.padding(.vertical, 7).instrument(18)
  }
  var brake: some View {
    Text("BRAKE").font(.system(size: 11, weight: .bold))
      .frame(width: 64, height: size)
      .background(braking ? Color.orange : .clear, in: Capsule())
      .instrument()
      .overlay(
        FingerArea(identifier: "Brake", label: "按住刹车", value: braking ? "按下" : "松开") { event in
          if event.phase == .down { deck.action(8) }
          braking = !event.ended
          deck.brake = braking
          deck.air = braking
        }.id(resetToken))
  }
  var gear: some View {
    Button {
      deck.action(4)
    } label: {
      VStack(spacing: 0) {
        Text("GEAR").font(.system(size: 10, weight: .medium, design: .rounded))
        Text(data.gear > 0.99 ? "DN" : data.gear < 0.01 ? "UP" : "···")
          .font(.system(size: 14, weight: .bold, design: .monospaced)).foregroundStyle(
            on(16) ? sea : .white)
      }.frame(width: 58, height: size).contentShape(Rectangle())
    }.instrument(16).accessibilityLabel("起落架").accessibilityIdentifier("Gear")
      .accessibilityValue(on(16) ? "Down" : "Up")
  }
  var strip: some View {
    HStack(spacing: 8) {
      Text(String(format: "M %.2f", data.mach)).foregroundStyle(sea)
      Text(String(format: "%.0f m/s", data.speed))
      Text(String(format: "%.0f m", data.altitude))
    }.font(.system(size: 13, weight: .semibold, design: .monospaced))
      .padding(.horizontal, 13).frame(height: 34).instrument().allowsHitTesting(false)
  }
  private func powerControls(_ layout: TouchLayout) -> some View {
    HStack(alignment: .bottom, spacing: 8) {
      if leftStick && !layout.stackPower { auxiliary(layout) }
      VStack(spacing: 6) {
        if !layout.gearBeside { gear }
        if layout.stackPower { brake }
        power(layout.throttle)
      }
      if !leftStick && !layout.stackPower { auxiliary(layout) }
    }
  }
  private func auxiliary(_ layout: TouchLayout) -> some View {
    VStack(spacing: 7) {
      if layout.gearBeside { gear }
      brake
    }
  }
  private func flightControls(_ d: CGFloat) -> some View {
    VStack(spacing: 8) {
      stick(d)
      pedals(d)
    }
  }
  func controls(_ layout: TouchLayout) -> some View {
    ZStack(alignment: .top) {
      toolbar(layout).padding(.leading, layout.leading).padding(.trailing, layout.trailing)
      if !clear {
        if !seated {
          strip.frame(maxWidth: .infinity, alignment: layout.divided ? .leading : .center)
            .padding(.top, size + 7).padding(.leading, layout.divided ? layout.leading : 0)
        }
        HStack(alignment: .bottom, spacing: 0) {
          if leftStick { flightControls(layout.pads) } else { powerControls(layout) }
          Spacer(minLength: 0)
          if leftStick { powerControls(layout) } else { flightControls(layout.pads) }
        }.padding(.leading, layout.padLeft).padding(.trailing, layout.padRight)
          .frame(maxHeight: .infinity, alignment: .bottom)
        if on(32) {
          Button {
            deck.choose(data.preset)
          } label: {
            item("arrow.counterclockwise", "重新开始")
          }
          .instrument().padding(.leading, layout.divided ? layout.leading + 6 : 0)
          .padding(.top, layout.divider != nil ? size + 52 : 0)
          .frame(
            maxWidth: .infinity, maxHeight: .infinity,
            alignment: layout.divider != nil ? (layout.divided ? .topLeading : .top) : .center)
        }
      }
    }
    .padding(.top, layout.top)
    .padding(.bottom, layout.bottom)
    .buttonStyle(.plain)
    .onChange(of: layout) { _, _ in releaseControls() }
    .onChange(of: leftStick) { _, _ in releaseControls() }
    .onChange(of: on(2)) { _, paused in if paused { releaseControls() } }
  }
  var body: some View {
    ZStack {
      // Camera gestures use the exact Metal bounds, not the inset input frame.
      Viewport(deck: deck, active: phase == .active)
        .overlay(
          FingerArea(identifier: "Look", label: "") { event in
            let w = max(1, event.size.width)
            let h = max(1, event.size.height)
            if event.phase == .release && !event.dragged {
              deck.tap(Float(event.point.x / w), Float(event.point.y / h))
            } else if event.phase == .move && event.dragged {
              deck.input.pan += Float(event.delta.width / w) * 3.1
              deck.input.tilt -= Float(event.delta.height / h) * 1.48
            }
          }.id(resetToken)
        )
        .ignoresSafeArea()
      if #available(iOS 27.1, *) {
        GeometryReader { safe in
          GeometryReader { proxy in
            controls(proxy.layout(large: largeControls, safe: safe.safeAreaInsets))
          }.ignoresSafeArea(.container, edges: .horizontal)
        }
      } else {
        GeometryReader { proxy in controls(proxy.layout(large: largeControls)) }
      }
      if deck.info.status == 0 {
        Text(deck.error.isEmpty ? "SKYARC   /   正在加载飞行场景" : deck.error)
          .padding(18).instrument().allowsHitTesting(false)
      }
    }
    .background(Color.black.ignoresSafeArea())
    .onChange(of: phase) { _, p in if p != .active { releaseControls() } }
    .onChange(of: data.preset) { old, new in if old != 0 && new != old { releaseControls() } }
    .statusBarHidden()
    .persistentSystemOverlays(.hidden)
    .defersSystemGestures(on: [.bottom])
  }
}
#endif
