#if os(iOS)
import Metal
import QuartzCore
import SwiftUI

enum DetailLevel: String, CaseIterable {
  case economy = "省电"
  case balanced = "均衡"
  case fine = "精细"
  var pixels: CGFloat {
    switch self {
    case .economy: return 1248
    case .balanced: return 1536
    case .fine: return 2112
    }
  }
}

@MainActor final class Deck: ObservableObject {
  @Published var info = ArcInfo()
  @Published var error = ""
  @Published var quality =
    DetailLevel(rawValue: UserDefaults.standard.string(forKey: "skyarc.detail") ?? "")
    ?? .balanced
  {
    didSet {
      if !idleTest && !verify && !args.contains("--capture") && !args.contains("--ui-test") {
        UserDefaults.standard.set(quality.rawValue, forKey: "skyarc.detail")
      }
    }
  }
  let idleTest = ProcessInfo.processInfo.arguments.contains("--idle-test")
  var pausedStill = false
  var testFrame = 0
  var input = ArcInput()
  var brake = false
  var air = false
  var frame = 0
  var sequence = ""
  var last: CFTimeInterval = 0
  let args = ProcessInfo.processInfo.arguments
  var verify: Bool { args.contains("--verify") }
  var report: URL {
    let token =
      args.firstIndex(of: "--id").flatMap { $0 + 1 < args.count ? UInt64(args[$0 + 1]) : nil }
      ?? 0
    return URL.documentsDirectory.appending(path: "flight-check-\(token).txt")
  }

  init() {
    input.throttle = -1
    input.tapX = -1
    func param(_ name: String) -> UInt32 {
      if let index = args.firstIndex(of: name), index + 1 < args.count {
        return UInt32(args[index + 1]) ?? 0
      }
      return 0
    }
    if verify || idleTest || args.contains("--ui-test") { quality = .balanced }
    if args.contains("--fine") { quality = .fine }
    input.preset = param("--preset")
    input.seek = param("--seek")
    if args.contains("--outside") { action(1) }
    if args.contains("--freeze") { action(2) }
    if args.contains("--dusk") { action(16) }
    if args.contains("--console") { action(512) }
  }
  func action(_ flag: UInt32) { input.flags |= flag }
  func choose(_ scene: UInt32) {
    neutral()
    input.preset = scene
  }
  func neutral() {
    input.pitch = 0
    input.roll = 0
    input.yaw = 0
    input.throttle = -1
    brake = false
    air = false
    input.pan = 0
    input.tilt = 0
  }
  func stick(_ x: Float, _ y: Float) {
    action(8)
    input.pitch = max(-1, min(1, y))
    input.roll = max(-1, min(1, x))
  }
  func tap(_ x: Float, _ y: Float) {
    input.tapX = x
    input.tapY = y
  }
  func snapshot(width: UInt32, height: UInt32, dt: Float) -> ArcInput {
    if verify {
      // Exercise the real command queue on successive presented frames.
      switch frame {
      case 0: choose(1)
      case 6: tap(0.5 - 0.4 * Float(height) / Float(width), 0.79)
      case 8: tap(0.5, 0.79)
      case 10: tap(0.5 + 0.4 * Float(height) / Float(width), 0.79)
      case 12: action(1)
      case 18:
        stick(0.28, 0.62)
        input.throttle = 1.15
      case 41:
        stick(0, 0)
        action(4)
      case 45, 52: action(2)
      case 56:
        action(1)
        choose(2)
      case 61: choose(3)
      case 66:
        action(512)
        action(128)
      case 70: choose(1)
      case 76:
        choose(12)
        input.seek = 165
      case 85:
        input.seek = 251
        action(2)
      case 90:
        choose(13)
        input.seek = 260
      case 99:
        choose(1)
        action(1)
      case 103: action(512)
      case 105: tap(0.5, 0.675)
      case 112: choose(1)
      default: break
      }
    }
    input.dt = dt
    input.width = width
    input.height = height
    var result = input
    if brake { result.flags |= 1024 }
    if air { result.flags |= 2048 }
    input.flags = 0
    input.preset = 0
    input.seek = 0
    input.pan = 0
    input.tilt = 0
    input.tapX = -1
    input.throttle = -1
    return result
  }
  func received(_ out: ArcInfo, _ time: Double, _ request: ArcInput) {
    if frame == 0 && args.contains("--capture") {
      try? "\(out.tick) \(out.camera) \(out.preset)".write(
        to: report, atomically: true, encoding: .utf8)
    }
    if verify && frame <= 120 {
      sequence +=
        "\(frame) \(out.tick) \(out.camera) \(out.pressed) \(out.pages) \(out.preset) \(out.speed) \(out.altitude) \(out.mach) \(out.bank) \(out.throttle) \(out.gear) \(request.width) \(request.height)\n"
      if frame % 8 == 0 || frame == 120 {
        try? sequence.write(to: report, atomically: true, encoding: .utf8)
      }
    }
    if time - last > 0.088 || request.flags != 0 || request.preset != 0 || request.tapX >= 0 {
      info = out
      last = time
    }
    frame += 1
  }
}

final class RenderSurface: UIView {
  override class var layerClass: AnyClass { CAMetalLayer.self }
  private var game: UnsafeMutableRawPointer?
  private var link: CADisplayLink?
  var deck: Deck?
  private var lastSize: (UInt32, UInt32) = (0, 0)
  private var refresh = true
  private var waiting = false
  var active = true {
    didSet {
      if active != oldValue { refresh = true }
      if !active {
        deck?.neutral()
        timestamp = 0
      }
      link?.isPaused = !active
    }
  }
  private var timestamp: TimeInterval = 0
  override func didMoveToWindow() {
    super.didMoveToWindow()
    guard window != nil else {
      stop()
      return
    }
    guard link == nil else { return }
    let link = CADisplayLink(target: self, selector: #selector(drawFrame(_:)))
    #if targetEnvironment(simulator)
      link.preferredFramesPerSecond = 30
    #else
      link.preferredFramesPerSecond = 60
    #endif
    self.link = link
    link.isPaused = !active
    link.add(to: .main, forMode: .common)
  }
  func stop() {
    link?.invalidate()
    link = nil
    if let game {
      arcgame_close(game)
      self.game = nil
    }
    timestamp = 0
    refresh = true
    waiting = false
  }
  @objc func drawFrame(_ link: CADisplayLink) {
    guard active, window != nil, let deck, bounds.width > 8, bounds.height > 8,
      let metal = layer as? CAMetalLayer
    else { return }
    // Test the production pause gate via the actual CADisplayLink.
    if deck.idleTest {
      deck.testFrame += 1
      switch deck.testFrame {
      case 29: deck.action(8192)
      case 42: deck.quality = .fine
      case 55: deck.quality = .economy
      case 68: deck.action(2)
      default: break
      }
    }
    let cap = deck.quality.pixels
    #if !targetEnvironment(simulator)
      let rate = deck.quality == .economy ? 30 : 60
      if link.preferredFramesPerSecond != rate { link.preferredFramesPerSecond = rate }
    #endif
    let ratio = min(max(1, traitCollection.displayScale), cap / max(bounds.width, bounds.height))
    let w = 2 * UInt32(bounds.width * ratio / 2)
    let h = 2 * UInt32(bounds.height * ratio / 2)
    if game == nil {
      metal.isOpaque = true
      game = arcgame_open(Unmanaged.passUnretained(metal).toOpaque(), w, h)
    }
    guard let game else {
      fail("Metal 初始化失败")
      return
    }
    let dt = timestamp > 0 ? Float(link.timestamp - timestamp) : 0
    timestamp = link.timestamp
    var req = deck.snapshot(width: w, height: h, dt: dt)
    let changed =
      req.preset != 0 || req.seek != 0 || req.flags != 0 || req.tapX >= 0 || req.throttle >= 0
      || req.pan != 0 || req.tilt != 0
    // Keep touch and lifecycle callbacks responsive without re-rendering an
    // unchanged paused scene. Never consume the time spent paused on resume.
    let redraw = refresh || !deck.pausedStill || changed || lastSize != (w, h) || deck.verify
    if deck.idleTest && deck.testFrame <= 80 {
      deck.sequence +=
        "\(deck.testFrame),\(redraw ? 1:0),\(w),\(h),\(deck.frame),\(deck.info.tick),\(deck.info.pages)\n"
      if deck.testFrame == 80 {
        try? deck.sequence.write(to: deck.report, atomically: true, encoding: .utf8)
      }
    }
    if !redraw { return }
    if deck.pausedStill || waiting { req.dt = 0 }
    let out = arcgame_draw(game, req)
    if out.status == 2 {
      deck.input = req
      deck.input.flags &= ~UInt32(3072)
      waiting = true
      refresh = true
      return
    }
    lastSize = (w, h)
    waiting = false
    refresh = false
    deck.pausedStill = out.pressed & 2 != 0
    if out.status == 0 {
      fail("渲染已停止")
      return
    }
    if out.status == 1 { deck.received(out, timestamp, req) }
  }
  func fail(_ error: String) {
    stop()
    deck?.error = error
    NSLog("SkyArc %@", error)
  }
}
struct Viewport: UIViewRepresentable {
  var deck: Deck
  var active: Bool
  func makeUIView(context: Context) -> RenderSurface {
    let v = RenderSurface()
    v.deck = deck
    v.active = active
    return v
  }
  func updateUIView(_ view: RenderSurface, context: Context) { view.active = active }
  static func dismantleUIView(_ view: RenderSurface, coordinator: ()) { view.stop() }
}
#endif
