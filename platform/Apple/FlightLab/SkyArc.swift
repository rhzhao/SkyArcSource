import SwiftUI

private let sea = Color(red: 0.39, green: 0.99, blue: 0.84)
private let dark = Color(red: 0.012, green: 0.057, blue: 0.095)
private let routes: [(UInt32, String, String)] = [
  (1, "掠海", "water.waves"), (2, "跑道起飞", "airplane.departure"), (3, "进近着陆", "airplane.arrival"),
  (12, "跨音速", "wind"), (13, "翼尖涡流", "tornado"), (5, "海岸线", "map"), (11, "穿云", "cloud"),
  (4, "爬升", "arrow.up.right"),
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
      #if os(visionOS)
        .defaultSize(width: 1280, height: 760)
        .windowResizability(.contentMinSize)
      #endif
  }
}
struct FlightScreen: View {
  @StateObject private var deck = Deck()
  @Environment(\.scenePhase) private var phase
  @State private var clear = false
  @State private var last = CGSize.zero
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
    #if os(visionOS)
      56
    #else
      43
    #endif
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
    Label(text, systemImage: symbol).font(.system(size: size * 0.32, weight: .semibold)).fixedSize()
      .padding(.horizontal, 14).frame(height: size).contentShape(Rectangle())
  }
  // The window ornament gives gaze/pinch users large targets without
  // covering any part of the rendered instruments.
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

  #if os(visionOS)
    private var instruments: some View {
      HStack(spacing: 12) {
        if seated {
          panelActions
        } else {
          Button {
            deck.choose(12)
          } label: {
            Label("跨音速", systemImage: "wind")
          }
          Button {
            deck.choose(13)
          } label: {
            Label("翼尖涡流", systemImage: "tornado")
          }
          Button {
            deck.action(1)
          } label: {
            Label("回到座舱", systemImage: "viewfinder")
          }
        }
        Divider().frame(height: 27)
        Button {
          deck.action(32)
        } label: {
          Label("回正", systemImage: "scope")
        }
      }.font(.headline).labelStyle(.titleAndIcon).padding(12).glassBackgroundEffect(in: Capsule())
    }
  #endif
  var toolbar: some View {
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
              Text(scene)
              Image(systemName: "chevron.down").font(.caption2)
            }.font(.system(size: size * 0.34, weight: .bold)).padding(.horizontal, 14).frame(
              height: size)
          }.accessibilityLabel("飞行场景")
          Divider().frame(height: 18)
          Button {
            if on(1) { deck.action(64) } else { deck.action(8) }
          } label: {
            Text(handle).font(.system(size: size * 0.295, weight: .semibold, design: .monospaced))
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
            item(seated ? "viewfinder" : "airplane", seated ? "座舱" : "跟随")
          }
          .accessibilityLabel("内外视角").accessibilityValue(seated ? "座舱" : "跟随")
          .accessibilityIdentifier("Camera")
          Divider().frame(height: 18)
          icon(seated ? "gauge.with.dots.needle.50percent" : "camera.rotate", "仪表特写或切换跟随镜头") {
            deck.action(seated ? 512 : 256)
          }
          icon("scope", "回正视线") { deck.action(32) }
          Menu {
            if seated {
              panelActions
              Divider()
            }
            Button(on(4) ? "切换至黄昏" : "切换至白天") { deck.action(16) }
            Button(on(8) ? "仪表增亮" : "仪表调暗") { deck.action(128) }
            Button("切换跟随镜头") { deck.action(256) }
            Button("重播当前场景") { deck.choose(max(1, data.preset)) }
          } label: {
            Image(systemName: "ellipsis").frame(width: size, height: size).contentShape(Rectangle())
          }
          .accessibilityLabel("显示与回放")
        }.instrument(size / 2)
      } else {
        Spacer()
      }
      icon(clear ? "eye.slash" : "eye", "隐藏或显示控件") { clear.toggle() }.instrument(size / 2).opacity(
        clear ? 0.55 : 1)
    }.fixedSize(horizontal: false, vertical: true)
  }
  func stick(_ d: CGFloat) -> some View {
    ZStack {
      Circle().fill(dark.opacity(0.40)).overlay(Circle().stroke(.white.opacity(0.45), lineWidth: 1))
      Circle().stroke(.white.opacity(0.33), style: StrokeStyle(lineWidth: 1, dash: [2, 5])).padding(
        10)
      ForEach(0..<4) { i in
        Rectangle().fill(.white.opacity(0.67)).frame(width: 1.5, height: 10).offset(y: 8 - d / 2)
          .rotationEffect(.degrees(Double(i) * 90))
      }
      Circle().fill(sea.opacity(0.28)).overlay(Circle().stroke(sea, lineWidth: 1.2)).frame(
        width: d * 0.37, height: d * 0.37
      )
      .overlay(Circle().fill(sea).frame(width: 7, height: 7)).offset(tip)
    }.frame(width: d, height: d).contentShape(Circle())
      .gesture(
        DragGesture(minimumDistance: 0).onChanged { v in
          let x = v.location.x - d / 2
          let y = v.location.y - d / 2
          let l = max(d * 0.34, hypot(x, y))
          tip = CGSize(width: x / l * d * 0.32, height: y / l * d * 0.32)
          deck.stick(Float(x / l), Float(y / l))
        }.onEnded { _ in
          tip = .zero
          deck.stick(0, 0)
        }
      ).accessibilityLabel("摇杆")
  }
  func power(_ h: CGFloat) -> some View {
    let level = throttle ?? CGFloat(data.throttle) / 1.2
    return VStack(spacing: 4) {
      Text("\(Int(round(level*120)))%").font(.system(size: 14, weight: .bold, design: .monospaced))
        .foregroundStyle(level > 0.835 ? .orange : sea)
      ZStack(alignment: .bottom) {
        Capsule().fill(.white.opacity(0.2)).frame(width: 4)
        Capsule().fill(level > 0.835 ? .orange : sea).frame(width: 4, height: h * level)
        Rectangle().fill(.orange).frame(width: 23, height: 2).offset(y: -h * 5 / 6)
        Capsule().fill(.white).frame(width: 27, height: 8).offset(y: 4 - h * level)
      }.frame(width: size + 12, height: h).contentShape(Rectangle()).gesture(
        DragGesture(minimumDistance: 0).onChanged { v in
          let pos = max(0, min(1, 1 - v.location.y / h))
          throttle = pos
          deck.input.throttle = Float(pos) * 1.2
        }.onEnded { _ in throttle = nil }
      ).accessibilityLabel("推力")
      Text("THR").font(.system(size: 10, weight: .bold, design: .rounded)).padding(.top, 4)
    }.padding(.vertical, 11).instrument(18)
  }
  func pedals(_ w: CGFloat) -> some View {
    ZStack {
      HStack {
        Image(systemName: "chevron.left")
        Spacer()
        Image(systemName: "chevron.right")
      }.padding(.horizontal, 10).font(.caption2)
      Capsule().fill(sea).frame(width: 19, height: 7).offset(x: yaw * w * 0.29)
    }.frame(width: w, height: size * 0.85).instrument().contentShape(Rectangle())
      .gesture(
        DragGesture(minimumDistance: 0).onChanged { v in
          yaw = min(1, max(-1, (v.location.x - w / 2) / (w * 0.32)))
          deck.action(8)
          deck.input.yaw = Float(yaw)
        }.onEnded { _ in
          yaw = 0
          deck.input.yaw = 0
        }
      ).accessibilityLabel("方向舵")
  }
  var strip: some View {
    HStack(spacing: 8) {
      Text(String(format: "M %.2f", data.mach)).foregroundStyle(sea)
      Text(String(format: "%.0f m/s", data.speed))
      Text(String(format: "%.0f m", data.altitude))
    }.font(.system(size: size * 0.3, weight: .semibold, design: .monospaced)).padding(
      .horizontal, 13
    ).frame(height: size * 0.8).instrument()
  }
  func controls(_ area: CGSize) -> some View {
    let d = min(size * 3, area.height * 0.32)
    return VStack(spacing: 6) {
      toolbar
      if !clear && !seated { strip }
      Spacer()
      if !clear {
        HStack(alignment: .bottom, spacing: 8) {
          VStack(spacing: 7) {
            Button {
              deck.action(4)
            } label: {
              VStack(spacing: 0) {
                Text("GEAR").font(.system(size: 10, weight: .medium, design: .rounded))
                Text(data.gear > 0.99 ? "DN" : data.gear < 0.01 ? "UP" : "···")
                  .font(.system(size: 14, weight: .bold, design: .monospaced)).foregroundStyle(
                    on(16) ? sea : Color.white)
              }.frame(width: size + 12, height: size).contentShape(Rectangle())
            }.instrument(16).accessibilityLabel("起落架").accessibilityIdentifier("Gear")
              .accessibilityValue(on(16) ? "Down" : "Up")
            power(d * 0.87)
          }
          Text("BRAKE").font(.system(size: 11, weight: .bold)).frame(
            width: size * 1.48, height: size
          )
          .background(braking ? Color.orange : .clear, in: Capsule()).instrument()
          .contentShape(Rectangle()).gesture(
            DragGesture(minimumDistance: 0).onChanged { _ in
              braking = true
              deck.action(8)
              deck.brake = true
              deck.air = true
            }.onEnded { _ in
              braking = false
              deck.brake = false
              deck.air = false
            })
          Spacer()
          if on(32) {
            Button {
              deck.choose(data.preset)
            } label: {
              item("arrow.counterclockwise", "重新开始")
            }.instrument()
          }
          Spacer()
          VStack(spacing: 10) {
            stick(d)
            pedals(d)
          }
        }
      }
    }.buttonStyle(.plain)
  }
  var body: some View {
    GeometryReader { proxy in
      ZStack {
        Color.black
        Viewport(deck: deck, active: phase == .active)
          .contentShape(Rectangle())
          .gesture(
            DragGesture(minimumDistance: 4).onChanged { v in
              deck.input.pan += Float((v.translation.width - last.width) / proxy.size.width) * 3.1
              deck.input.tilt -=
                Float((v.translation.height - last.height) / proxy.size.height) * 1.48
              last = v.translation
            }.onEnded { _ in last = .zero }
          )
          .simultaneousGesture(
            SpatialTapGesture().onEnded { v in
              deck.tap(
                Float(v.location.x / proxy.size.width), Float(v.location.y / proxy.size.height))
            })
        controls(proxy.size)
          .padding(.horizontal, size * 0.35)
          .padding(.top, size * 0.32)
          .padding(.bottom, size * 0.46)
          .padding(.horizontal, proxy.size.width / proxy.size.height > 1.95 ? 32 : 0)
        if deck.info.status == 0 {
          Text(deck.error.isEmpty ? "SKYARC   /   正在加载飞行场景" : deck.error)
            .padding(18).instrument()
        }
      }
    }.onChange(of: phase) { _, newPhase in
      if newPhase != .active {
        tip = .zero
        yaw = 0
        throttle = nil
        braking = false
        last = .zero
      }
    }.ignoresSafeArea()
      #if os(iOS)
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
      #else
        .frame(minWidth: 820, minHeight: 480)
        .ornament(
          visibility: clear ? .hidden : .visible, attachmentAnchor: .scene(.bottom),
          contentAlignment: .top
        ) {
          instruments.padding(.top, 16)
        }
      #endif
  }
}
