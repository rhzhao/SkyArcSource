#if os(iOS) || os(macOS)
import SwiftUI
#if os(macOS)
import AppKit
#else
import UIKit
#endif

let routes: [(UInt32, String, String)] = [
  (1, "掠海", "water.waves"), (2, "跑道起飞", "airplane.departure"), (3, "进近着陆", "airplane.arrival"),
  (14, "滨海城区", "building.2"), (15, "南部海湾", "sailboat"), (16, "冷启动", "power"), (17, "林海", "tree"),
  (18, "航站楼", "airplane.circle"), (19, "高山湖", "mountain.2"),
  (12, "跨音速", "wind"), (13, "翼尖涡流", "tornado"), (5, "海岸线", "map"), (11, "穿云", "cloud"),
  (20, "幕墙飞越", "building.columns"), (4, "爬升", "arrow.up.right"),
]

let quadRoutes: [(UInt32,String,String)] = [
  (14,"中央公园","leaf"),
  (1,"掠海","water.waves"), (16,"冷启动","power"),
  (15,"南部海湾","sailboat"),
  (2,"机场跑道","road.lanes"), (18,"航站楼","airplane.circle"), (5,"海岸线","map"),
  (17,"林海","tree"), (19,"高山湖","mountain.2"), (11,"云层上空","cloud")
]

struct QuadIcon: View {
  var body: some View {
    ZStack {
      ForEach(0..<4) { i in
        VStack(spacing: 0) {
          Circle().stroke(lineWidth: 1.5).frame(width: 8,height: 8)
          Capsule().frame(width: 2,height: 6)
        }.offset(y: -7).rotationEffect(.degrees(45 + 90 * Double(i)))
      }
      RoundedRectangle(cornerRadius: 2).frame(width: 6,height: 11)
    }.frame(width: 23,height: 23)
  }
}
struct FlightChoice {
  // Menu order is independent of the existing route and automation IDs.
  static func launchTime(_ args: [String]) -> Int? {
    if args.contains("--night") { return 2 }
    if args.contains("--dusk") { return 1 }
    if args.contains("--sunset") { return 3 }
    return nil
  }
  static let times = [0, 1, 3, 2]
  static let names = ["白天", "黄昏", "夜晚", "落日"]
  static let icons = ["sun.max", "sun.haze", "moon.stars", "sunset"]
  var route: UInt32 = 14
  var time = 0
  var drone = false
  var locations: [(UInt32,String,String)] { drone ? quadRoutes : routes }
  var name: String { locations.first { $0.0 == route }?.1 ?? "掠海" }
  var period: String { Self.names[time] }
}

// No engine state, renderer, CADisplayLink or live world preview on this screen.
struct Departure: View {
  let start: (FlightChoice) -> Void
  #if os(iOS)
  @State private var editing = false
  @State private var choice = FlightChoice(route: 1, drone: CommandLine.arguments.contains("--drone"))
  #else
  let openEditor: () -> Void
  @State private var choice = FlightChoice(drone: CommandLine.arguments.contains("--drone"))
  #endif
  private let mint = Color(red: 0.38, green: 0.96, blue: 0.83)
  private let ink = Color(red: 0.025, green: 0.066, blue: 0.11)
  private let order: [UInt32] = [1,14,19,2,3,16,5,15,17,18,20,11,4,12,13]

  @ViewBuilder private var coast: some View {
    if let url = Bundle.main.url(forResource: choice.drone ? "Quad" : "Coast", withExtension: "jpg") {
      #if os(macOS)
        if let img = NSImage(contentsOf: url) { Image(nsImage: img).resizable().scaledToFill() }
      #else
        if let img = UIImage(contentsOfFile: url.path) { Image(uiImage: img).resizable().scaledToFill() }
      #endif
    }
  }

  private func vehicles(_ small: Bool) -> some View {
    HStack(spacing: 4) {
      ForEach([false,true], id: \.self) { drone in
        let selected = choice.drone == drone
        Button {
          choice.drone = drone
          if !choice.locations.contains(where: { $0.0 == choice.route }) { choice.route = 14 }
        } label: {
          HStack(spacing: 7) {
            if drone { QuadIcon() } else { Image(systemName: "airplane").rotationEffect(.degrees(-35)) }
            Text(drone ? "四轴无人机" : "固定翼").lineLimit(1).minimumScaleFactor(0.7)
          }.font(.system(size: small ? 14 : 17,weight: .semibold))
            .frame(maxWidth: .infinity).frame(height: small ? 42 : 50)
            .foregroundStyle(selected ? ink : Color.white)
            .background(selected ? mint : Color.clear, in: RoundedRectangle(cornerRadius: 11))
            .contentShape(Rectangle())
        }.accessibilityIdentifier(drone ? "Vehicle-Quad" : "Vehicle-Jet")
          .accessibilityAddTraits(selected ? .isSelected : [])
      }
    }.buttonStyle(.plain).padding(4).background(ink.opacity(0.86),in:RoundedRectangle(cornerRadius:14))
  }

  private func poster(_ small: Bool) -> some View {
    VStack(alignment: .leading) {
      HStack(spacing: 9) {
        if choice.drone { QuadIcon().foregroundStyle(mint) } else { Image(systemName: "airplane").rotationEffect(.degrees(-32)).foregroundStyle(mint) }
        Text("SKYARC").italic().tracking(3)
      }.font(.system(size: small ? 19 : 26, weight: .black))
      Spacer()
      #if os(macOS)
      Text("选择机型").font(.system(size: small ? 13 : 16, weight: .semibold))
      vehicles(small).padding(.bottom,small ? 6 : 16)
      #endif
      let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "—"
      let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "—"
      Text("FLIGHT LAB    /    \(version)   •   \(build)")
        .font(.system(size: small ? 10 : 12, weight: .bold, design: .monospaced)).foregroundStyle(mint)
      HStack(alignment:.firstTextBaseline) {
        Text(choice.name).font(.system(size: small ? 29 : 43, weight:.bold))
        Text(choice.period).font(.system(size: small ? 14 : 18)).foregroundStyle(.white.opacity(0.8))
      }
    }.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
      .padding(small ? 16 : 32)
      .background {
        GeometryReader { proxy in
          coast.frame(width: proxy.size.width, height: proxy.size.height)
            .overlay(LinearGradient(colors: [ink.opacity(0.58),.clear,ink.opacity(0.58),ink.opacity(0.94)], startPoint:.top, endPoint:.bottom))
            .clipped()
        }.ignoresSafeArea()
      }
  }

  private func editorButton(_ title: String, small: Bool, action: @escaping () -> Void) -> some View {
    Button(action: action) {
      HStack(spacing: 9) {
        Image(systemName: "map").foregroundStyle(mint)
        Text(title)
        Spacer()
        Image(systemName: "chevron.right").foregroundStyle(.white.opacity(0.65))
      }.font(.system(size: small ? 14 : 16, weight: .medium))
        .padding(.horizontal, 15).frame(height: small ? 44 : 50)
        .background(.white.opacity(0.07), in: RoundedRectangle(cornerRadius: 12))
        .contentShape(Rectangle())
    }.accessibilityIdentifier("DepartureStudio")
  }

  #if os(iOS)
  private func phoneSetup(_ small: Bool, height: CGFloat) -> some View {
    let tight = height < 418
    let gap: CGFloat = tight ? 7 : (small ? 12 : 18)
    let row: CGFloat = small ? 44 : 54
    return VStack(alignment: .leading, spacing: gap) {
      if !tight {
        Text("选择机型").font(.system(size: small ? 17 : 21, weight: .bold))
      }
      vehicles(small)
      if !tight {
        Text("起始点").font(.system(size: small ? 14 : 16, weight: .semibold))
          .foregroundStyle(.white.opacity(0.72))
      }
      HStack(spacing: 8) {
        ForEach([UInt32(1),16],id: \.self) { id in
          let selected = choice.route == id
          Button { choice.route = id } label: {
            Label(id == 1 ? "掠海" : "冷启动", systemImage: id == 1 ? "water.waves" : "power")
              .font(.system(size: small ? 15 : 17, weight: .semibold))
              .frame(maxWidth: .infinity).frame(height: row)
              .foregroundStyle(selected ? mint : .white)
              .background(selected ? mint.opacity(0.12) : .white.opacity(0.06), in: RoundedRectangle(cornerRadius: 11))
              .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(selected ? mint : .clear))
              .contentShape(Rectangle())
          }.accessibilityIdentifier("Route-\(id)").accessibilityAddTraits(selected ? .isSelected : [])
        }
      }
      if !tight {
        Text("时间").font(.system(size: small ? 14 : 16, weight: .semibold))
          .foregroundStyle(.white.opacity(0.72))
      }
      timeSelector(small)
      editorButton("地图编辑器", small: small) { editing = true }
      departButton(small)
    }.buttonStyle(.plain).padding(.vertical, tight ? 6 : gap)
  }
  #else
  private func setup(_ small: Bool, height: CGFloat) -> some View {
    let gap: CGFloat = small ? 5 : 9
    let row: CGFloat = min(small ? 40 : 57, max(29, (height - (small ? 143 : 228))/5))
    return VStack(alignment:.leading, spacing:gap) {
      Text("选择飞行场景").font(.system(size: small ? 17 : 23, weight:.bold)).padding(.bottom,gap/2)
      LazyVGrid(columns: Array(repeating:GridItem(.flexible(),spacing:gap),count:3), spacing:gap) {
        ForEach(choice.drone ? quadRoutes.map { $0.0 } : order,id:\.self) { id in
          if let item = choice.locations.first(where: { $0.0 == id }) {
            let selected = choice.route == id
            Button { choice.route = id } label: {
              HStack(spacing: small ? 4 : 7) {
                Image(systemName:item.2)
                Text(item.1).lineLimit(1)
              }.font(.system(size:small ? 12 : 15, weight:.medium)).minimumScaleFactor(0.7)
                .frame(maxWidth:.infinity).frame(height:row)
                .foregroundStyle(selected ? mint : .white.opacity(0.88))
                .background(selected ? mint.opacity(0.12) : .white.opacity(0.065),in:RoundedRectangle(cornerRadius:9))
                .overlay(RoundedRectangle(cornerRadius:9).strokeBorder(selected ? mint : .white.opacity(0.07)))
                .contentShape(Rectangle())
            }.accessibilityIdentifier("Route-\(id)").accessibilityAddTraits(selected ? .isSelected : [])
          }
        }
      }
      if choice.drone {
        VStack(alignment: .leading, spacing: small ? 4 : 8) {
          #if os(macOS)
          Text("WASD 平移    Q / E 转向    Shift / Ctrl 升降").fontWeight(.semibold)
          Text("松键悬停，按 C 切换云台，拖动画面调整视角").foregroundStyle(.white.opacity(0.70))
          #else
          Text("左杆    升降 · 转向      右杆    前后 · 平移").fontWeight(.semibold)
          Text("松杆悬停，拖动画面调整视角").foregroundStyle(.white.opacity(0.70))
          #endif
        }.font(.system(size: small ? 12 : 15)).lineLimit(1).minimumScaleFactor(0.75)
          .frame(maxWidth: .infinity, alignment: .leading)
          .padding(small ? 10 : 16).background(.white.opacity(0.055),in: RoundedRectangle(cornerRadius:10))
      }
      timeSelector(small)
      editorButton("地图 / 资产编辑器", small: small, action: openEditor)
      departButton(small)
    }.buttonStyle(.plain)
  }
  #endif

  private func timeSelector(_ small: Bool) -> some View {
      HStack(spacing:2) {
        ForEach(FlightChoice.times, id: \.self) { i in
          Button { choice.time = i } label: {
            Label(FlightChoice.names[i],systemImage:FlightChoice.icons[i])
              .lineLimit(1).minimumScaleFactor(0.75)
              .font(.system(size:small ? 13 : 15,weight:.semibold))
              .frame(maxWidth:.infinity).frame(height:small ? 44 : 46)
              .background(choice.time == i ? Color.white.opacity(0.14) : Color.clear,in:RoundedRectangle(cornerRadius:8))
              .foregroundStyle(choice.time == i ? mint : .white.opacity(0.68))
              .contentShape(Rectangle())
          }.accessibilityIdentifier("Time-\(i)").accessibilityAddTraits(choice.time == i ? .isSelected : [])
        }
      }.padding(3).background(.white.opacity(0.05),in:RoundedRectangle(cornerRadius:11))
  }

  private func departButton(_ small: Bool) -> some View {
      Button { start(choice) } label: {
        HStack {
          Text("开始飞行")
          Spacer()
          Image(systemName:"arrow.right")
        }.font(.system(size:small ? 16 : 18,weight:.bold)).padding(.horizontal,18)
          .frame(height:small ? 44 : 53).foregroundStyle(ink).background(mint,in:RoundedRectangle(cornerRadius:11))
      }.keyboardShortcut(.defaultAction).accessibilityIdentifier("Depart")
  }

  var body: some View {
    GeometryReader { proxy in
      let small = proxy.size.height<500 || proxy.size.width<820
      HStack(spacing:0) {
        poster(small)
        ScrollView {
          Group {
            #if os(iOS)
            phoneSetup(small, height: proxy.size.height)
            #else
            setup(small, height: proxy.size.height)
            #endif
          }.frame(minHeight:proxy.size.height,alignment:.center)
           .padding(.horizontal, small ? 12 : 30)
        }.frame(width:proxy.size.width*(small ? 0.54 : 0.50))
      }
    }.foregroundStyle(.white).background(ink.ignoresSafeArea()).preferredColorScheme(.dark)
    #if os(iOS)
    .fullScreenCover(isPresented: $editing) {
      StudioScreen(exitTitle: "返回开始菜单") { editing = false }.statusBarHidden()
    }
    #endif
  }
}

#if os(macOS)
@main @MainActor final class MenuHost: NSObject, NSApplicationDelegate, NSWindowDelegate {
  weak var menu: NSWindow?
  private var editor: NSWindow?
  private var studio: Studio?
  func showStudio() {
    if let editor { editor.makeKeyAndOrderFront(nil); return }
    let s = Studio(frame: NSRect(x: 0, y: 0, width: 860, height: 740))
    studio = s
    let editor = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1220, height: 780),
                          styleMask: [.titled,.closable,.resizable,.miniaturizable], backing: .buffered, defer: false)
    editor.isReleasedWhenClosed = false
    editor.title = "SkyArc   /   地图与资产编辑器"
    editor.contentView = NSHostingView(rootView: Panel(s: s, close: { [weak editor] in editor?.performClose(nil) }))
    editor.contentMinSize = NSSize(width: 900, height: 640)
    editor.delegate = self
    editor.acceptsMouseMovedEvents = true
    self.editor = editor
    editor.center()
    menu?.orderOut(nil)
    editor.makeKeyAndOrderFront(nil)
    s.resumeDraft()
  }
  func windowWillClose(_ notification: Notification) {
    studio?.backup(immediate: true)
    studio?.refresh?.cancel()
    studio = nil
    editor = nil
    menu?.makeKeyAndOrderFront(nil)
  }
  func applicationWillTerminate(_ notification: Notification) { studio?.backup(immediate: true) }
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
  static func fly(_ arguments: [String]) -> Never {
    let engine = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/sky-arc").path
    let argv = ([engine] + arguments).map { strdup($0) } + [nil]
    _ = argv.withUnsafeBufferPointer { execv(engine,$0.baseAddress!) }
    perror("SkyArc")
    exit(1)
  }

  static func main() {
    let args = Array(CommandLine.arguments.dropFirst())
    if args.contains(where: { $0.hasPrefix("--") }) && !args.contains("--preview") && !args.contains("--studio-editor") { fly(args) }
    let app = NSApplication.shared
    let host = MenuHost()
    app.delegate = host
    app.setActivationPolicy(.regular)
    let frame = NSRect(x:0,y:0,width:1080,height:670)
    let window = NSWindow(contentRect:frame,styleMask:[.titled,.closable,.miniaturizable],backing:.buffered,defer:false)
    window.title = "SkyArc"
    let view = NSHostingView(rootView: Departure(start: { c in
      window.orderOut(nil)
      fly(["--preset",String(c.route),["--day","--dusk","--night","--sunset"][c.time],"--follow"] + (c.drone ? ["--drone"] : []))
    }, openEditor: { host.showStudio() }))
    window.contentView = view
    window.center()
    window.makeKeyAndOrderFront(nil)
    host.menu = window
    app.activate(ignoringOtherApps:true)
    if args.contains("--studio-editor") { host.showStudio() }
    DispatchQueue.main.asyncAfter(deadline: .now()+0.8) {
      let s = host.studio!
      let dir = URL(fileURLWithPath:"./reports/world143/base")
      let a = try! s.decode(Data(contentsOf:dir.appendingPathComponent("Studio.json")))
      s.restore(a)
      precondition(s.regions.count == 16 && a.layer[3] == 292890)
      for keep in [true,false] {
        let before = s.current()
        s.clearPlans(keepingTerrain:keep)
        let data = try! JSONEncoder().encode(s.current())
        let out = try! s.decode(data)
        precondition(out.selected == a.selected && out.poly == a.poly)
        precondition(before.rotation == out.rotation && before.distance == out.distance && before.tilt == out.tilt)
        precondition(out.regions!.count == a.regions!.count)
        for (r,q) in zip(a.regions!,out.regions!) {
           precondition(r.id == q.id && r.name == q.name && r.polygonXZ == q.polygonXZ && q.requirements.isEmpty)
        }
        precondition(keep ? out.layer == a.layer : out.layer.count == 6)
        try! data.write(to:dir.appendingPathComponent(keep ? "保留圈选和地形.json" : "仅保留圈选.json"))
        s.clearPlans(keepingTerrain:keep)
        s.undo()
        precondition(s.d.layer == a.layer && s.regions.map{$0.requirements} == a.regions!.map{$0.requirements})
        print("file passed",keep,out.layer.count)
      }
      s.verifyLake()
      print("lake passed")
      s.verifyRoads()
      print("roads and links passed")
      host.editor?.performClose(nil)
      exit(0)
    }
    withExtendedLifetime((host,window)) { app.run() }
  }
}
#endif
#endif
