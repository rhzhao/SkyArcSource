#if os(iOS) || os(macOS)
import SwiftUI
#if os(macOS)
import AppKit
#else
import UIKit
#endif

let routes: [(UInt32, String, String)] = [
  (1, "掠海", "water.waves"), (2, "跑道起飞", "airplane.departure"), (3, "进近着陆", "airplane.arrival"),
  (14, "滨海城区", "building.2"), (15, "北湾渔港", "sailboat"), (16, "冷启动", "power"), (17, "林海", "tree"),
  (18, "航站楼", "airplane.circle"), (19, "高山湖", "mountain.2"),
  (12, "跨音速", "wind"), (13, "翼尖涡流", "tornado"), (5, "海岸线", "map"), (11, "穿云", "cloud"),
  (20, "幕墙飞越", "building.columns"), (4, "爬升", "arrow.up.right"),
]

struct FlightChoice {
  var route: UInt32 = 14
  var time = 0
  var name: String { routes.first { $0.0 == route }?.1 ?? "掠海" }
  var period: String { ["白天", "黄昏", "夜晚"][time] }
}

// No engine state, renderer, CADisplayLink or live world preview on this screen.
struct Departure: View {
  let start: (FlightChoice) -> Void
  @State private var choice = FlightChoice()
  private let mint = Color(red: 0.38, green: 0.96, blue: 0.83)
  private let ink = Color(red: 0.025, green: 0.066, blue: 0.11)
  private let order: [UInt32] = [1,14,19,2,3,16,5,15,17,18,20,11,4,12,13]

  @ViewBuilder private var coast: some View {
    if let url = Bundle.main.url(forResource: "Coast", withExtension: "jpg") {
      #if os(macOS)
        if let img = NSImage(contentsOf: url) { Image(nsImage: img).resizable().scaledToFill() }
      #else
        if let img = UIImage(contentsOfFile: url.path) { Image(uiImage: img).resizable().scaledToFill() }
      #endif
    }
  }

  private func poster(_ small: Bool) -> some View {
    VStack(alignment: .leading) {
      HStack(spacing: 9) {
        Image(systemName: "airplane").rotationEffect(.degrees(-32)).foregroundStyle(mint)
        Text("SKYARC").italic().tracking(3)
      }.font(.system(size: small ? 19 : 26, weight: .black))
      Spacer()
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
            .overlay(LinearGradient(colors: [ink.opacity(0.58),.clear,.clear,ink.opacity(0.94)], startPoint:.top, endPoint:.bottom))
            .clipped()
        }.ignoresSafeArea()
      }
  }

  private func setup(_ small: Bool, height: CGFloat) -> some View {
    let gap: CGFloat = small ? 5 : 9
    let row: CGFloat = min(small ? 40 : 57, max(29, (height - (small ? 143 : 228))/5))
    return VStack(alignment:.leading, spacing:gap) {
      Text("选择飞行场景").font(.system(size: small ? 17 : 23, weight:.bold)).padding(.bottom,gap/2)
      LazyVGrid(columns: Array(repeating:GridItem(.flexible(),spacing:gap),count:3), spacing:gap) {
        ForEach(order,id:\.self) { id in
          if let item = routes.first(where: { $0.0 == id }) {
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
      HStack(spacing:2) {
        ForEach(0..<3, id:\.self) { i in
          Button { choice.time = i } label: {
            Label(["白天","黄昏","夜晚"][i],systemImage:["sun.max","sunset","moon.stars"][i])
              .font(.system(size:small ? 13 : 15,weight:.semibold))
              .frame(maxWidth:.infinity).frame(height:small ? 29 : 41)
              .background(choice.time == i ? Color.white.opacity(0.14) : Color.clear,in:RoundedRectangle(cornerRadius:8))
              .foregroundStyle(choice.time == i ? mint : .white.opacity(0.68))
              .contentShape(Rectangle())
          }.accessibilityIdentifier("Time-\(i)").accessibilityAddTraits(choice.time == i ? .isSelected : [])
        }
      }.padding(3).background(.white.opacity(0.05),in:RoundedRectangle(cornerRadius:11)).padding(.vertical,gap)
      Button { start(choice) } label: {
        HStack {
          Text("开始飞行")
          Spacer()
          Image(systemName:"arrow.right")
        }.font(.system(size:small ? 16 : 18,weight:.bold)).padding(.horizontal,18)
          .frame(height:small ? 39 : 53).foregroundStyle(ink).background(mint,in:RoundedRectangle(cornerRadius:11))
      }.keyboardShortcut(.defaultAction).accessibilityIdentifier("Depart")
    }.buttonStyle(.plain)
  }

  var body: some View {
    GeometryReader { proxy in
      let small = proxy.size.height<500 || proxy.size.width<820
      HStack(spacing:0) {
        poster(small)
        ScrollView {
          setup(small, height:proxy.size.height)
            .frame(minHeight:proxy.size.height,alignment:.center)
            .padding(.horizontal, small ? 12 : 30)
        }.frame(width:proxy.size.width*(small ? 0.54 : 0.50))
      }
    }.foregroundStyle(.white).background(ink.ignoresSafeArea()).preferredColorScheme(.dark)
  }
}

#if os(macOS)
@main @MainActor final class MenuHost: NSObject, NSApplicationDelegate {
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
    if args.contains(where: { $0.hasPrefix("--") }) && !args.contains("--preview") { fly(args) }
    let app = NSApplication.shared
    let host = MenuHost()
    app.delegate = host
    app.setActivationPolicy(.regular)
    let frame = NSRect(x:0,y:0,width:1080,height:670)
    let window = NSWindow(contentRect:frame,styleMask:[.titled,.closable,.miniaturizable],backing:.buffered,defer:false)
    window.title = "SkyArc"
    let view = NSHostingView(rootView: Departure { c in
      window.orderOut(nil)
      fly(["--preset",String(c.route),["--day","--dusk","--night"][c.time],"--follow"])
    })
    window.contentView = view
    window.center()
    window.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps:true)
    if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--preview" {
      DispatchQueue.main.asyncAfter(deadline:.now()+0.6) {
        if let rep = view.bitmapImageRepForCachingDisplay(in:view.bounds) {
          view.cacheDisplay(in:view.bounds,to:rep)
          try! rep.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments[2]))
        }
        exit(0)
      }
    }
    withExtendedLifetime((host,window)) { app.run() }
  }
}
#endif
#endif
