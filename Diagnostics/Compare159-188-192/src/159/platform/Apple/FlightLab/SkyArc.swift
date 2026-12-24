#if os(iOS)
import SwiftUI

private let sea = Color(red: 0.39, green: 0.99, blue: 0.84)
private let dark = Color(red: 0.012, green: 0.057, blue: 0.095)
private let visibilityNames = ["随天气", "16 公里", "8 公里", "3.5 公里"]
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
struct SkyArc: View {
  @State private var selection = FlightChoice(route: 1, drone: CommandLine.arguments.contains("--drone"))
  @State private var editing = CommandLine.arguments.contains("--studio-editor")
  @State private var choice: FlightChoice? = {
    let direct = ["--duo", "--verify", "--profile-simulator", "--ui-test", "--idle-test", "--capture", "--preset"]
    let args = CommandLine.arguments
    guard args.contains(where: direct.contains) else { return nil }
    return FlightChoice(route: 0, time: FlightChoice.launchTime(args) ?? 0, drone: args.contains("--drone"))
  }()
  var body: some View {
      Group {
        if editing { AtlasView { editing = false } }
        else if let current = choice {
          FlightScreen(choice: current, openStudio: { choice = nil; editing = true }, back: { choice=nil })
        } else {
          Departure(start: { choice = $0 }, openEditor: { editing = true }, choice: $selection).statusBarHidden()
        }
      }.preferredColorScheme(.dark)
  }
}
struct FlightScreen: View {
  let openStudio: () -> Void
  let back: () -> Void
  let choice: FlightChoice
  @StateObject private var deck: Deck
  init(choice: FlightChoice, openStudio: @escaping () -> Void, back: @escaping () -> Void) {
    self.openStudio = openStudio
    self.back = back
    self.choice = choice
    _deck = StateObject(wrappedValue: Deck(choice))
  }
  @Environment(\.scenePhase) private var phase
  @State private var clear = CommandLine.arguments.contains("--clean")
  @AppStorage("skyarc.floatingLeftStick") private var leftStick = false
  @AppStorage("skyarc.largeControls") private var largeControls = false
  @State private var resetToken = 0
  @State private var anchor: CGPoint?
  @State private var viewport = CGRect.zero
  @State private var tip = CGSize.zero
  @State private var liftTip = CGSize.zero
  @State private var yaw: CGFloat = 0
  @State private var braking = false
  @State private var throttle: CGFloat?
  private var data: ArcInfo { deck.info }
  private static let version: String = {
    let info = Bundle.main.infoDictionary
    let release = info?["CFBundleShortVersionString"] as? String ?? "—"
    let build = info?["CFBundleVersion"] as? String ?? "—"
    return "v" + release + " (" + build + ")"
  }()
  private var rayMode: String { !on(256) ? "OFF" : "SCENE" }
  private var monitor: some View {
    VStack(alignment: .leading, spacing: 2) {
      Text(Self.version).foregroundStyle(sea)
      Text(deck.readings)
      Text(deck.renderStatus).foregroundStyle(.secondary)
      if !deck.fxStatus.isEmpty { Text(deck.fxStatus).foregroundStyle(sea) }
      Text("RT  " + rayMode).foregroundStyle(on(256) ? sea : .secondary)
    }
    .font(.system(size: 10, weight: .semibold, design: .monospaced))
    .lineLimit(2).fixedSize().frame(width: 117, alignment: .leading)
    .padding(.vertical, 6).padding(.horizontal, 8).instrument(10)
    .accessibilityElement(children: .combine).accessibilityIdentifier("PerformanceReadout")
    .allowsHitTesting(false)
  }
  private var debugButton: some View {
    icon("ladybug.fill", "性能调试", deck.debugging) { deck.toggleMeter() }
      .accessibilityIdentifier("DebugHUD")
      .accessibilityValue(deck.debugging ? "开" : "关")
  }
  private func on(_ bit: UInt32) -> Bool { data.pressed & bit != 0 }
  private enum Flyout: String {
    case routes = "飞行场景", settings = "飞行设置", stations = "观景机位"
    case airport = "机场与山海", demos = "飞行演示"
    case detail = "画质", visibility = "能见度", weather = "天气与反射", touch = "触控布局"
    var parent: Flyout? {
      switch self {
      case .routes, .settings: return nil
      case .airport, .demos: return .routes
      default: return .settings
      }
    }
  }
  @State private var flyout: Flyout? = {
    #if targetEnvironment(simulator)
      if CommandLine.arguments.contains("--show-routes") { return .routes }
      if CommandLine.arguments.contains("--show-settings") { return .settings }
    #endif
    return nil
  }()
  private var period: Int { on(8192) ? 3 : (on(4096) ? 2 : (on(4) ? 0 : 1)) }
  private var weather: Int { Int((data.pressed >> 6) & 3) }
  private var range: Int { Int((data.pressed >> 9) & 3) }
  private let climates = ["晴朗","海雾","阵风"]

  private func open(_ page: Flyout) {
    releaseControls()
    flyout = page
  }
  private func row(_ title: String, _ glyph: String, value: String = "", checked: Bool = false,
                   page: Flyout? = nil, action: @escaping () -> Void = {}) -> some View {
    Button {
      flyout = page
      if page == nil { action() }
    } label: {
      HStack(spacing: 12) {
        Image(systemName: glyph).frame(width: 23).foregroundStyle(sea)
        Text(title).fontWeight(.medium)
        Spacer(minLength: 4)
        if !value.isEmpty { Text(value).foregroundStyle(.secondary).font(.subheadline) }
        if checked { Image(systemName: "checkmark").foregroundStyle(sea) }
        if page != nil { Image(systemName: "chevron.right").font(.caption.bold()).foregroundStyle(.secondary) }
      }
      .font(.system(size: 16)).lineLimit(1).minimumScaleFactor(0.82)
      .padding(.horizontal, 13).frame(maxWidth: .infinity, minHeight: 48)
      .background(checked ? sea.opacity(0.13) : Color.white.opacity(0.052), in: RoundedRectangle(cornerRadius: 12))
      .contentShape(Rectangle())
    }.accessibilityLabel(title)
  }
  private var periodButtons: some View {
    HStack(spacing: 5) {
      ForEach(FlightChoice.times, id: \.self) { i in
        Button {
          flyout = nil
          if period != i { deck.setTime(i) }
        } label: {
          HStack(spacing: 5) {
            Image(systemName: FlightChoice.icons[i]+".fill")
            Text(FlightChoice.names[i]).lineLimit(1).minimumScaleFactor(0.8)
          }
          .font(.system(size: 14, weight: .semibold))
          .foregroundStyle(period == i ? dark : .white)
          .frame(maxWidth: .infinity, minHeight: 46)
          .background(period == i ? sea : Color.white.opacity(0.09), in: RoundedRectangle(cornerRadius: 12))
          .contentShape(Rectangle())
        }
        .accessibilityIdentifier("TimeOfDay-\(i)")
        .accessibilityAddTraits(period == i ? .isSelected : [])
      }
    }.padding(.bottom, 5)
  }
  private func routeRows(_ ids: [UInt32]) -> some View {
    ForEach(ids, id: \.self) { id in
      if let pair = choice.locations.first(where: { $0.0 == id }) {
        row(pair.1, pair.2, checked: id == data.preset) { deck.choose(id) }
      }
    }
  }
  @ViewBuilder private var settingRows: some View {
    row("画质", "display", value: deck.quality.rawValue, page: .detail).accessibilityIdentifier("DetailMenu")
    row("天气与反射", "cloud.sun", value: climates[weather], page: .weather).accessibilityIdentifier("WeatherMenu")
    row("能见度", "cloud.fog", value: visibilityNames[range], page: .visibility).accessibilityIdentifier("VisibilityMenu")
    if !choice.drone {
      row("触控布局", "hand.draw", value: leftStick ? "左手" : "右手", page: .touch).accessibilityIdentifier("TouchMenu")
      if !on(1) && !stations.isEmpty {
        row("地面观景机位", "binoculars", page: .stations).accessibilityIdentifier("ViewpointMenu")
      }
    } else {
      row(largeControls ? "标准双摇杆" : "加大双摇杆", "plus.magnifyingglass") { largeControls.toggle() }
    }
    row("三维地图与标注", "map.fill") { openStudio() }.accessibilityIdentifier("StudioEntry")
    row("回正视线", "scope") { deck.action(32) }
    if seated {
      row("仪表特写", "gauge.with.dots.needle.50percent") { deck.action(512) }
      row(["航图 7 km","航图 3 km","航图 15 km"][Int(data.pages & 3)], "map") { deck.action(4096) }
      row(data.pages & 4 == 0 ? "飞行数据" : "姿态仪", "gauge") { deck.action(8192) }
      row(data.pages & 8 == 0 ? "油箱分布" : "发动机", "fuelpump") { deck.action(16384) }
    }
    if !choice.drone {
      row(on(8) ? "仪表增亮" : "仪表调暗", "sun.min") { deck.action(128) }
      row(data.camera == 1 ? "初始视角" : "跟踪视角 · 360°", "camera.rotate") { deck.action(256) }
    }
    row(choice.drone ? "返回起点" : "重播当前场景", "arrow.counterclockwise") { deck.choose(max(1,data.preset)) }
  }
  @ViewBuilder private func entries(_ page: Flyout) -> some View {
    switch page {
    case .routes:
      periodButtons
      if choice.drone {
        row("返回开始菜单", "house") { back() }.accessibilityIdentifier("ReturnHome")
        routeRows(quadRoutes.map { $0.0 })
      } else {
        routeRows([14,1,15,16])
        row("机场与山海", "mountain.2", page: .airport)
        row("飞行演示", "wind", page: .demos)
        row("从头播放", "arrow.counterclockwise") { deck.choose(max(1,data.preset)) }
        row("返回开始菜单", "house") { back() }.accessibilityIdentifier("ReturnHome")
      }
    case .airport: routeRows([2,3,18,19,17,5])
    case .demos: routeRows([4,11,12,13,20])
    case .settings:
      periodButtons
      settingRows
    case .stations:
      row("返回跟踪视角", "airplane") { deck.selectStation(31) }
      ForEach(stations, id: \.0) { point in
        row(point.1, "binoculars", checked: data.camera == point.0) { deck.selectStation(point.0) }
      }
    case .touch:
      row(leftStick ? "改用右手摇杆" : "改用左手摇杆", "hand.draw") { leftStick.toggle() }
      row(largeControls ? "标准摇杆" : "加大摇杆", "plus.magnifyingglass") { largeControls.toggle() }
    case .detail:
      ForEach(DetailLevel.allCases, id: \.self) { level in
        row(level.rawValue, "display", checked: deck.quality == level) { deck.quality = level }
      }
    case .weather:
      ForEach(0..<3,id: \.self) { i in
        row(climates[i], ["sun.max","cloud.fog","wind"][i], checked: weather == i) {
          deck.action(UInt32(32768) << i)
        }
      }
      if deck.quality == .economy {
        row("省电模式 · 光追已关闭", "rays") {}.disabled(true)
      } else {
        row(on(256) ? "关闭场景光追与反射" : "开启场景光追与反射", "rays", checked: on(256)) { deck.action(262144) }
      }
    case .visibility:
      ForEach(0..<4,id: \.self) { i in
        row(visibilityNames[i], "eye", checked: range == i) { deck.setRange(UInt32(i)) }
          .accessibilityIdentifier("Visibility-\(i)")
      }
    }
  }
  private func menuPanel(_ page: Flyout, _ layout: TouchLayout) -> some View {
    let left = page == .routes || page.parent == .routes
    let spare = layout.area.width - layout.leading - layout.trailing
    let width = min(326, layout.divided ? spare / 2 - 10 : spare)
    let top = layout.top + size + 7
    let height = max(136, min(568, (layout.divided ? layout.area.height : layout.divider?.minY ?? layout.area.height) - top - layout.bottom))
    return ZStack(alignment: left ? .topLeading : .topTrailing) {
      Color.black.opacity(0.22).ignoresSafeArea().contentShape(Rectangle())
        .onTapGesture { flyout = nil }.accessibilityHidden(true)
      VStack(spacing: 7) {
        HStack(spacing: 0) {
          if let parent = page.parent {
            icon("chevron.left", "返回上级") { flyout = parent }
          }
          Text(page.rawValue).font(.headline).padding(.leading, page.parent == nil ? 12 : 0)
          Spacer()
          icon("xmark", "关闭菜单") { flyout = nil }.accessibilityIdentifier("DismissPanel")
        }
        ScrollView {
          VStack(spacing: 5) { entries(page) }.padding(.horizontal, 2)
        }.id(page).scrollBounceBehavior(.basedOnSize)
      }
      .padding(.horizontal, 10).padding(.bottom, 11).padding(.top, 3)
      .frame(width: width).frame(maxHeight: height)
      .background(dark.opacity(0.975), in: RoundedRectangle(cornerRadius: 22))
      .overlay(RoundedRectangle(cornerRadius: 22).strokeBorder(.white.opacity(0.17)))
      .shadow(color: .black.opacity(0.35), radius: 16, y: 7)
      .padding(.top, top).padding(.leading, layout.leading).padding(.trailing, layout.trailing)
    }
    .buttonStyle(.plain).foregroundStyle(.white)
    .accessibilityAction(.escape) { flyout = nil }
  }
  private var seated: Bool { data.camera == 7 }
  private var stations: [(UInt32, String)] {
    switch data.preset {
    case 15: return [(8,"南湾全景"),(11,"海岸丘陵"),(12,"群岛"),(20,"岩岸")]
    case 14: return [
      (9,"中心城区全景"),(15,"滨河大道"),
      (30,"体育场"),(32,"滨河摩天轮"),
      (33,"大学回廊"),(34,"植物温室"),(35,"旧交易所"),(36,"潟湖酒店"),
      (37,"旧港钟楼"),(38,"鱼市场"),(39,"轮渡总站"),(40,"潮汐大厅"),
      (45,"山坡街巷"),(49,"北岸木屋"),(50,"林边公寓"),(51,"北岸街区"),(67,"街角店"),(66,"购物广场"),(70,"海湾远眺"),(71,"中央公园"),(74,"喷泉广场"),
      (77,"入海口"),(78,"坝顶公路"),(79,"中心街区"),(80,"东侧山脊"),(82,"北岸海湾"),(83,"环岛公路"),(84,"度假海滩")
    ]
    case 16: return [(14,"跑道旁")]
    case 2, 3, 18: return [(10,"廊桥"),(13,"展机坪"),(62,"填海机场"),(63,"机库与油库"),(68,"航站楼"),(69,"登机口"),(75,"海上进近灯桥"),(76,"远眺双跑道"),(81,"机场南山")]
    case 19: return [(18,"木屋"),(19,"半岛全景"),(21,"栈桥"),(22,"缆车"),(23,"索道"),(24,"山顶站"),(46,"峡谷河流"),(47,"东部湖泊"),(56,"双河全景"),(55,"东湖飞瀑"),(52,"雪线悬瀑"),(54,"西湖跌水"),(58,"东谷堰塞湖"),(59,"西谷堰塞湖"),(53,"双河汇流湖"),(57,"西部山脊")]
    default: return []
    }
  }
  private var viewpoint: String {
    if choice.drone { return data.camera == 0 ? "云台" : "跟踪" }
    return stations.first { $0.0 == data.camera }?.1 ?? (seated ? "座舱" : (data.camera == 0 ? "初始" : "跟踪"))
  }
  private var scene: String { choice.locations.first { $0.0 == max(data.preset, 1) }?.1 ?? "飞行" }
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
  func toolbar(_ layout: TouchLayout) -> some View {
    HStack(spacing: 10) {
      if !clear {
        HStack(spacing: 0) {
          Button { open(.routes) } label: {
            HStack(spacing: 6) {
              if choice.drone { QuadIcon().foregroundStyle(sea) } else { Image(systemName: "airplane").rotationEffect(.degrees(-32)).foregroundStyle(sea) }
              if !layout.compact { Text(scene) }
              Image(systemName: "chevron.down").font(.caption2)
            }.font(.system(size: size * 0.34, weight: .bold)).padding(.horizontal, 14).frame(
              height: size).contentShape(Rectangle())
          }.accessibilityLabel("飞行场景 · " + FlightChoice.names[period]).accessibilityValue(scene).accessibilityIdentifier("ScenePicker").accessibilityInputLabels(["飞行场景"])
          Divider().frame(height: 18)
          if choice.drone {
            if !layout.compact {
              Text(data.altitude < 0.9 ? "着地" : (data.speed < 0.12 && abs(data.climb) < 0.1 ? "悬停" : "飞行"))
                .font(.system(size: 14, weight: .semibold)).foregroundStyle(sea).padding(.horizontal,12)
            }
          } else {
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
          }
          icon(on(2) ? "play.fill" : "pause.fill", "暂停或继续", on(2)) { deck.action(2) }
        }.instrument(size / 2)
        Spacer(minLength: 2)
        HStack(spacing: 0) {
          Button {
            deck.action(1)
          } label: {
            if choice.drone {
              item("camera.aperture", viewpoint)
            } else if layout.compact {
              Image(systemName: seated ? "viewfinder" : "airplane").frame(
                width: size, height: size
              ).contentShape(Rectangle())
            } else {
              item(seated ? "viewfinder" : (data.camera >= 8 ? "binoculars" : "airplane"), data.camera >= 8 ? "观景" : viewpoint)
            }
          }
          .accessibilityLabel("内外视角").accessibilityValue(viewpoint)
          .accessibilityIdentifier("Camera")
          Divider().frame(height: 18)
          if !layout.slim && !choice.drone {
            icon(seated ? "gauge.with.dots.needle.50percent" : "camera.rotate", seated ? "仪表特写" : (data.camera == 1 ? "切换到初始视角" : "切换到跟踪视角")) {
              deck.action(seated ? 512 : 256)
            }
          }
          if !layout.compact { icon("scope", "回正视线") { deck.action(32) } }
          if !layout.slim { debugButton }
          Button { open(.settings) } label: {
            Image(systemName: "ellipsis").frame(width: size, height: size).contentShape(
              Rectangle())
          }
          .accessibilityLabel("显示与回放").accessibilityIdentifier("DisplayMenu").accessibilityValue(
            deck.quality.rawValue)
        }.instrument(size / 2)
      } else {
        Spacer()
      }
      if !CommandLine.arguments.contains("--clean") {
        icon(clear ? "eye.slash" : "eye", "隐藏或显示控件") {
          releaseControls()
          if deck.debugging { deck.toggleMeter() }
          clear.toggle()
        }.instrument(size / 2)
          .opacity(
            clear ? 0.55 : 1)
      }
    }.fixedSize(horizontal: false, vertical: true)
  }
  private func releaseControls() {
    deck.neutral()
    anchor = nil
    tip = .zero
    liftTip = .zero
    yaw = 0
    throttle = nil
    braking = false
    resetToken &+= 1
  }

  func stick(_ d: CGFloat, left: Bool = false) -> some View {
    let tip = left ? liftTip : self.tip
    return ZStack {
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
      .allowsHitTesting(false)
  }
  private func floatingStick(_ layout: TouchLayout) -> some View {
    let zone = layout.stickZone(left: leftStick)
    let d = layout.pads
    let idle = CGPoint(x: leftStick ? d / 2 : zone.width - d / 2,
                       y: max(d / 2, zone.height - d / 2 - min(40, zone.height - d)))
    return FingerArea(identifier: "Stick", label: "飞行摇杆", value: tip == .zero ? "中立" : "操纵中") { event in
      anchor = event.ended ? nil : event.origin
      let v = event.ended ? .zero : TouchResponse.stick(event.point, from: event.origin, diameter: d)
      tip = CGSize(width: v.width * d * 0.31, height: v.height * d * 0.31)
      if v != .zero {
        deck.stick(Float(v.width), Float(v.height))
      } else {
        deck.input.pitch = 0
        deck.input.roll = 0
      }
      // Preserve deliberate taps on the right MFD under the transparent zone.
      if seated && event.phase == .release && !event.dragged && viewport.contains(event.windowPoint) {
        deck.tap(Float((event.windowPoint.x - viewport.minX) / viewport.width),
                 Float((event.windowPoint.y - viewport.minY) / viewport.height))
      }
    }.id(resetToken)
      .frame(width: zone.width, height: zone.height)
      .overlay {
        stick(d).opacity(anchor == nil ? 0.58 : 1).position(anchor ?? idle)
          .allowsHitTesting(false)
      }
      .position(x: zone.midX, y: zone.midY - layout.top)
  }
  private func quadStick(_ d: CGFloat, left: Bool) -> some View {
    let label = left ? "升降 · 转向" : "前后 · 平移"
    return VStack(spacing: 7) {
      Text(label).font(.system(size: 12,weight: .semibold))
        .padding(.horizontal,12).padding(.vertical,5).instrument().allowsHitTesting(false)
      FingerArea(identifier: left ? "LiftYaw" : "Travel", label: label) { event in
        let center = CGPoint(x: d/2, y: d/2)
        let v = event.ended ? .zero : TouchResponse.stick(event.point, from: center, diameter: d)
        let offset = CGSize(width: v.width*d*0.31, height: v.height*d*0.31)
        if left {
          liftTip = offset
          deck.input.yaw = Float(v.width)
          deck.input.climb = -Float(v.height)
        } else {
          tip = offset
          deck.input.roll = Float(v.width)
          deck.input.pitch = Float(v.height)
        }
      }.id(resetToken).frame(width:d,height:d).overlay { stick(d,left:left) }
    }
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
      if choice.drone {
        Text(String(format: "↕ %+.1f m/s", data.climb)).foregroundStyle(sea)
      } else if data.camera >= 8 {
        Text(viewpoint).foregroundStyle(sea)
      } else if data.preset == 16 && data.tick <= 720 {
        Image(systemName: "power").foregroundStyle(sea)
        Text(String(format: "起动  %.1f s", Float(data.tick) / 120)).foregroundStyle(sea)
        Text(String(format: "N1 %.0f%%", data.power))
      } else {
        Text(String(format: "M %.2f", data.mach)).foregroundStyle(sea)
      }
      Text(String(format: "%.0f m/s", data.speed))
      Text(String(format: "%.0f m", data.altitude)).accessibilityIdentifier(choice.drone ? "QuadHeight" : "Altitude")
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
  private func leftHandControls(_ layout: TouchLayout) -> some View {
    VStack(alignment: leftStick ? .trailing : .leading, spacing: 8) {
      powerControls(layout)
      pedals(max(130, layout.pads))
    }
  }
  func controls(_ layout: TouchLayout) -> some View {
    ZStack(alignment: .top) {
      toolbar(layout).padding(.leading, layout.leading).padding(.trailing, layout.trailing)
      if !clear {
        HStack(alignment: .top, spacing: 5) {
          if deck.debugging { monitor }
          if layout.slim { debugButton.instrument(size / 2) }
        }
        .frame(maxWidth: .infinity, alignment: .trailing)
        .padding(.top, size + 5).padding(.trailing, layout.trailing)
        if !seated && !(deck.debugging && layout.compact) {
          strip.frame(maxWidth: .infinity, alignment: layout.divided ? .leading : .center)
            .padding(.top, size + 7).padding(.leading, layout.divided ? layout.leading : 0)
        }
        if choice.drone {
          HStack {
            quadStick(layout.pads,left:true)
            Spacer()
            quadStick(layout.pads,left:false)
          }.padding(.leading,layout.padLeft).padding(.trailing,layout.padRight)
           .frame(maxHeight: .infinity,alignment: .bottom)
           .allowsHitTesting(!on(2))
        } else {
          floatingStick(layout)
          leftHandControls(layout)
            .padding(.leading, layout.padLeft).padding(.trailing, layout.padRight)
            .frame(maxWidth: .infinity, maxHeight: .infinity,
                   alignment: leftStick ? .bottomTrailing : .bottomLeading)
        }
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
    .allowsHitTesting(flyout == nil)
    .accessibilityHidden(flyout != nil)
    .overlay { if let flyout { menuPanel(flyout, layout) } }
    .onChange(of: layout) { _, _ in releaseControls() }
    .onChange(of: leftStick) { _, _ in releaseControls() }
    .onChange(of: on(2)) { _, paused in if paused { releaseControls() } }
  }
  var body: some View {
    ZStack {
      // Camera gestures use the exact Metal bounds, not the inset input frame.
      Viewport(deck: deck, active: phase == .active, attempt: deck.attempt)
        .onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { viewport = $0 }
        .overlay(
          FingerArea(identifier: "Look", label: "") { event in
            let w = max(1, event.size.width)
            let h = max(1, event.size.height)
            if event.phase == .release && !event.dragged {
              deck.tap(Float(event.point.x / w), Float(event.point.y / h))
            } else if event.phase == .move && event.dragged {
              deck.input.pan += Float(event.delta.width / w) * (data.camera == 1 ? 2 * Float.pi : 3.1)
              deck.input.tilt -= Float(event.delta.height / h) * 1.48
            }
          }.id(resetToken)
        )
        .ignoresSafeArea()
      if !deck.error.isEmpty {
        // A failure after takeoff must not hide behind live-looking controls.
        ZStack {
          Color.black.opacity(0.54).ignoresSafeArea()
          VStack(spacing: 14) {
            Text(deck.error).font(.headline).multilineTextAlignment(.center)
            HStack(spacing: 12) {
              Button("重试", action: deck.retry).tint(sea).accessibilityIdentifier("RetryFlight")
              Button("返回", action: back).tint(sea).accessibilityIdentifier("FailureReturn")
            }.buttonStyle(.bordered)
          }.padding(20).instrument()
        }
      } else if deck.info.status != 0 {
      if #available(iOS 27.1, *) {
        GeometryReader { safe in
          GeometryReader { proxy in
            controls(proxy.layout(large: largeControls, safe: safe.safeAreaInsets))
          }.ignoresSafeArea(.container, edges: .horizontal)
        }
      } else {
        GeometryReader { proxy in controls(proxy.layout(large: largeControls)) }
      }
      } else {
        HStack(spacing: 14) {
          ProgressView().tint(sea)
          Text("正在加载  \(choice.name) · \(choice.period)")
          Button("返回", action: back).tint(sea)
        }.padding(18).instrument()
      }
    }
    .overlay {
      if let target = deck.loadingPeriod, deck.error.isEmpty {
        ZStack {
          Color.black.opacity(0.54).ignoresSafeArea()
          HStack(spacing: 12) {
            ProgressView().tint(sea)
            Text("正在加载 · " + target).font(.headline)
            // The veil blocks the menu, so it carries its own way out.
            Button("返回", action: back).tint(sea).accessibilityIdentifier("LoadingReturn")
          }.padding(20).instrument()
        }
      }
    }
    .onChange(of: deck.error) { _, error in if !error.isEmpty { releaseControls() } }
    .background(Color.black.ignoresSafeArea())
    .onChange(of: phase) { _, p in if p != .active { releaseControls() } }
    .onChange(of: data.preset) { old, new in if old != 0 && new != old { releaseControls() } }
    .statusBarHidden()
    .persistentSystemOverlays(.hidden)
    .defersSystemGestures(on: [.bottom])
  }
}
#endif
