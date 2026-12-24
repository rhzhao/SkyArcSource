#if os(iOS)
import Metal
import QuartzCore
import SwiftUI
import Darwin

#if targetEnvironment(simulator)

  // Only the simulation clock is synthetic. Record wall time between successful
  // draw callbacks and host time spent in arcgame_draw (including drawable waits).
  // Neither is a GPU fence or an estimate of a physical iPhone's frame rate.
  private final class SimulatorProfile {
    private let count = 132
    var engineStart: CFTimeInterval = 0
    private var last: CFTimeInterval?
    private var rows: [String] = []
    private var waits = 0

    init() {
      rows.reserveCapacity(count)
    }

    func record(
      _ out: ArcInfo, _ request: ArcInput, _ started: CFTimeInterval, _ submitted: CFTimeInterval,
      to report: @autoclosure () -> URL
    ) {
      guard rows.count < count else { return }
      guard out.status == 1 else {
        waits += 1
        return
      }
      let interval = Int(((started - (last ?? started)) * 1e6).rounded())
      let cost = Int(((submitted - started) * 1e6).rounded())
      let startup = last == nil ? Int(((submitted - engineStart) * 1e6).rounded()) : 0
      last = started
      var usage = rusage()
      let peak = getrusage(RUSAGE_SELF, &usage) == 0 ? usage.ru_maxrss : -1
      let cpu = (Int64(usage.ru_utime.tv_sec)+Int64(usage.ru_stime.tv_sec))*1000000
        + Int64(usage.ru_utime.tv_usec)+Int64(usage.ru_stime.tv_usec)
      func sample<T>(_ flavor: Int32, _ value: inout T) -> Bool {
        var n = mach_msg_type_number_t(MemoryLayout<T>.stride / MemoryLayout<integer_t>.stride)
        return withUnsafeMutablePointer(to: &value) {
          $0.withMemoryRebound(to: integer_t.self, capacity: Int(n)) {
            task_info(mach_task_self_, task_flavor_t(flavor), $0, &n) == KERN_SUCCESS
          }
        }
      }
      var vm = task_vm_info_data_t()
      var power = task_power_info_v2_data_t()
      let memory = sample(TASK_VM_INFO, &vm) ? vm.phys_footprint : 0
      let gpu = sample(TASK_POWER_INFO_V2, &power) ? power.gpu_energy.task_gpu_utilisation : 0
      rows.append(
        "\(rows.count),\(out.preset),\(out.camera),\(out.tick),\(request.width),\(request.height),"
          + "\(interval),\(cost),\(waits),\(peak),\(startup),\(cpu),\(gpu),\(memory),\(vm.resident_size),"
          + "\(arcgame_metric(0)),\(arcgame_metric(1)),\(arcgame_metric(2)),\(out.pressed),\(arcgame_metric(3))"
      )
      waits = 0
      if rows.count == count {
        let header = "frame,preset,camera,tick,width,height,interval_us,draw_us,retries,peak_rss_bytes,startup_us,cpu_us,gpu_ticks,footprint_bytes,rss_bytes,submit_wait_ns,aa_ns,color_ns,flags,world_triangles\n"
        let csv = header + rows.joined(separator: "\n") + "\n"
        do {
          try csv.write(to: report(), atomically: true, encoding: .utf8)
        } catch {
          NSLog("SkyArc profile write failed %@", error.localizedDescription)
        }
      }
    }
  }
#endif

struct FlightMeter {
  private var started: CFTimeInterval = 0
  private var cpuStart: Double = 0
  private var frames = 0
  private var gpuTotal = 0.0
  private var gpuCount = 0
  private func cpuTime() -> Double {
    var u = rusage()
    guard getrusage(RUSAGE_SELF, &u) == 0 else { return -1 }
    return Double(u.ru_utime.tv_sec + u.ru_stime.tv_sec)
      + Double(u.ru_utime.tv_usec + u.ru_stime.tv_usec) * 1e-6
  }
  // CPU seconds per wall second, 100% per logical core. GPU samples in µs.
  mutating func record(_ now: CFTimeInterval, _ gpu: UInt32, drawn: Bool) -> String? {
    if started == 0 || now - started > 1.5 {
      started = now
      cpuStart = cpuTime()
      frames = 0
      gpuTotal = 0
      gpuCount = 0
      return nil
    }
    if drawn {
      frames += 1
      if gpu > 0 {
        gpuTotal += Double(gpu)
        gpuCount += 1
      }
    }
    let dt = now - started
    guard dt >= 0.5 else { return nil }
    let cpuEnd = cpuTime()
    let used = cpuStart >= 0 && cpuEnd >= cpuStart
      ? String(format: "%.0f%%", (cpuEnd - cpuStart)*100/dt) : "—"
    let ms = gpuCount == 0 ? "—" : String(format: "%.2f ms", gpuTotal/Double(gpuCount)/1000)
    let fps = String(format: "%.0f", Double(frames)/dt)
    started = now
    cpuStart = cpuEnd
    frames = 0
    gpuTotal = 0
    gpuCount = 0
    return "FPS \(fps)  CPUΣ \(used)\nGPU \(ms)"
  }
}

enum DetailLevel: String, CaseIterable {
  case economy = "省电"
  case balanced = "均衡"
  case native = "原生"

  static func saved(_ value: String?) -> Self {
    // Keep the user's prior selection across the Build 133 rename.
    if value == "精细" { return .native }
    return value.flatMap(Self.init(rawValue:)) ?? .balanced
  }

  var pixels: CGFloat {
    switch self {
    case .economy, .balanced: return 1536
    case .native: return 2112
    }
  }
}

@MainActor final class Deck: ObservableObject {
  @Published var info = ArcInfo()
  @Published var debugging = ProcessInfo.processInfo.arguments.contains("--debug-hud")
  @Published var readings = "FPS —  CPUΣ —\nGPU —"
  private var meter = FlightMeter()
  func toggleMeter() {
    meter = FlightMeter()
    readings = "FPS —  CPUΣ —\nGPU —"
    debugging.toggle()
  }
  @Published var fxStatus = ""
  var renderStatus: String {
    let thermal: String
    switch ProcessInfo.processInfo.thermalState {
    case .nominal: thermal = "正常"
    case .fair: thermal = "温热"
    case .serious: thermal = "高温"
    case .critical: thermal = "过热"
    @unknown default: thermal = "—"
    }
    return "\(input.width)×\(input.height)  \(thermal)"
  }
  func sample(_ gpu: UInt32, drawn: Bool) {
    if let text = meter.record(CACurrentMediaTime(), gpu, drawn: drawn) {
      readings = text
      if verify {
        try? text.write(to: report.appendingPathExtension("meter"), atomically: true, encoding: .utf8)
      }
    }
  }
  @Published var loadingPeriod: String?
  @Published var error = ""
  // Bumped by retry(). The viewport closes the failed game and opens a new one.
  @Published private(set) var attempt = 0
  private var launch = ArcInput()
  private var requestedPeriod: UInt32 = 0
  #if targetEnvironment(simulator)
    var fault = SimulatorFault(ProcessInfo.processInfo.arguments)
  #endif
  // Rebuild from the launch request, then restore the route, period,
  // visibility and weather the player last had. The flight itself restarts.
  func retry() {
    let last = info
    input = launch
    brake = false
    air = false
    pausedStill = false
    if last.status != 0 && last.preset != 0 {
      input.preset = last.preset
      setRange((last.pressed >> 9) & 3, save: false)
      let weather = (last.pressed >> 6) & 3
      if weather != 0 && weather <= 2 { action(32768 << weather) }
    }
    if requestedPeriod != 0 { input.period = requestedPeriod }
    loadingPeriod = last.status != 0
      ? (requestedPeriod != 0 ? FlightChoice.names[Int(requestedPeriod) - 1] : "飞行场景") : nil
    error = ""
    attempt += 1
    NSLog("SkyArc flight retry %d", attempt)
  }
  @Published var quality = DetailLevel.saved(UserDefaults.standard.string(forKey: "skyarc.detail")) {
    didSet {
      #if targetEnvironment(simulator)
        if profile != nil { return }
      #endif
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
  private var scriptedFrame = -1
  var sequence = ""
  var last: CFTimeInterval = 0
  let args = ProcessInfo.processInfo.arguments
  var verify: Bool { args.contains("--verify") }
  #if targetEnvironment(simulator)
    var simulationRate: Int {
      if args.contains("--profile-simulator") { return args.contains("--hz60") ? 60 : 30 }
      if verify || idleTest || args.contains("--ui-test") || args.contains("--capture") { return 30 }
      return 60
    }
  #endif
  #if targetEnvironment(simulator)
    fileprivate let profile: SimulatorProfile? = {
      let args = ProcessInfo.processInfo.arguments
      return args.contains("--profile-simulator")
        && !["--verify", "--idle-test", "--capture", "--ui-test"].contains(where: args.contains)
        ? SimulatorProfile() : nil
    }()
  #endif
  var report: URL {
    let token =
      args.firstIndex(of: "--id").flatMap { $0 + 1 < args.count ? UInt64(args[$0 + 1]) : nil }
      ?? 0
    return URL.documentsDirectory.appending(path: "flight-check-\(token).txt")
  }

  init(_ choice: FlightChoice) {
    input.drone = choice.drone ? 1 : 0
    input.throttle = -1
    input.tapX = -1
    func param(_ name: String) -> UInt32 {
      if let index = args.firstIndex(of: name), index + 1 < args.count {
        return UInt32(args[index + 1]) ?? 0
      }
      return 0
    }
    if verify || idleTest || args.contains("--ui-test") { quality = .balanced }
    #if targetEnvironment(simulator)
      if profile != nil { quality = .balanced }
    #endif
    if args.contains("--fine") { quality = .native }
    let savedRange = UserDefaults.standard.integer(forKey: "skyarc.visibility")
    var distance = UInt32(clamping: savedRange) & 3
    #if targetEnvironment(simulator)
      if profile != nil || args.contains("--capture") || args.contains("--visibility") {
        distance = param("--visibility") & 3
      }
    #endif
    if !idleTest && !verify { setRange(distance, save: false) }
    input.preset = param("--preset")
    if choice.route > 0 { input.preset = choice.route; setTime(choice.time) }
    input.seek = param("--seek")
    #if targetEnvironment(simulator)
      if args.contains("--capture") || profile != nil {
        selectStation(param("--station"))
        if args.contains("--no-rays") { action(262144) }
        if args.contains("--change-exterior") { action(256) }
      }
    #endif
    if args.contains("--outside") { action(1) }
    if args.contains("--freeze") { action(2) }
    if let time = FlightChoice.launchTime(args) { setTime(time) }
    if args.contains("--console") { action(512) }
    launch = input
  }
  func setRange(_ level: UInt32, save: Bool = true) {
    input.flags = (input.flags & ~(3 << 25)) | (1 << 27) | ((level & 3) << 25)
    if save { UserDefaults.standard.set(Int(level & 3), forKey: "skyarc.visibility") }
  }
  func setTime(_ index: Int) {
    input.period = UInt32(index + 1)
    requestedPeriod = input.period
  }
  func selectStation(_ id: UInt32) {
    // Mirror mobile.rs. Replace both parts even when two taps land in one frame.
    let mask: UInt32 = (31 << 20) | (3 << 29)
    input.flags = (input.flags & ~mask) | ((id & 31) << 20) | ((id & 96) << 24)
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
    input.climb = 0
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
    let newFrame = scriptedFrame != frame
    scriptedFrame = frame
    #if targetEnvironment(simulator)
      if newFrame && profile != nil && args.contains("--stream-jumps") {
        switch frame {
        case 20: selectStation(78)
        case 40: selectStation(79)
        case 60: selectStation(82)
        case 80: selectStation(31)
        case 100: input.seek = 815
        case 115: input.seek = 123
        default: break
        }
      }
      if newFrame && profile != nil && args.contains("--stream-transitions") {
        switch frame {
        case 20: choose(14)
        case 40: choose(3)
        case 60: choose(1)
        case 80: setTime(1)
        case 100: setTime(2)
        default: break
        }
      }
    #endif
    if verify && newFrame {
      // Exercise the real command queue on successive presented frames.
      switch frame {
      case 0: choose(1)
      case 6: tap(0.5 - 0.4 * Float(height) / Float(width), 0.79)
      case 8: tap(0.5, 0.79)
      case 10: tap(0.5 + 0.4 * Float(height) / Float(width), 0.79)
      case 12: action(1)
      #if targetEnvironment(simulator)
      case 13, 15: action(256)
      case 14, 16:
        action(256)
        action(262144)
      case 93, 96: action(262144)
      case 20: setTime(1)
      case 24: setTime(2)
      case 33: setTime(0)
      #endif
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
    input.economy = quality == .economy ? 1 : 0
    input.dt = dt
    input.width = width
    input.height = height
    var result = input
    #if targetEnvironment(simulator)
      if newFrame && frame == 0 && args.contains("--capture") {
        func angle(_ name: String) -> Float {
          guard let i = args.firstIndex(of: name), i+1 < args.count, let degrees = Float(args[i+1]) else {return 0}
          return degrees * Float.pi / 180
        }
        result.pan = angle("--orbit")
        result.tilt = angle("--elevation")
      }
    #endif
    if brake { result.flags |= 1024 }
    if air { result.flags |= 2048 }
    input.flags = 0
    input.period = 0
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
    if time - last > 0.088 || request.flags != 0 || request.period != 0 || request.preset != 0 || request.tapX >= 0 {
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
  private var previousQuality: DetailLevel?
  private var prepared = false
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
  private var afterLoad = false
  #if canImport(MetalFX)
    private struct Plan: Equatable {
      let input, output: CGSize
    }
    private var fx: FlightFX?
    private var attempted: Plan?
    private func discardFX() {
      fx = nil
      attempted = nil
    }

    // A full-screen Duo reports different native bounds on the two panels.
    // Windows smaller than the display only pay for the visible viewport.
    private func targetSize() -> CGSize {
      guard let screen = window?.windowScene?.screen else { return .zero }
      let native = screen.nativeBounds.size
      let wide = bounds.width >= bounds.height
      let a = max(native.width, native.height), b = min(native.width, native.height)
      let long = max(screen.bounds.width, screen.bounds.height)
      let short = min(screen.bounds.width, screen.bounds.height)
      return CGSize(width: ((wide ? a : b) * min(1, bounds.width / (wide ? long : short))).rounded(),
                    height: ((wide ? b : a) * min(1, bounds.height / (wide ? short : long))).rounded())
    }
  #endif
  override func didMoveToWindow() {
    super.didMoveToWindow()
    guard window != nil else {
      stop()
      return
    }
    guard link == nil else { return }
    let link = CADisplayLink(target: self, selector: #selector(drawFrame(_:)))
    #if targetEnvironment(simulator)
      link.preferredFramesPerSecond = deck?.simulationRate ?? 60
    #else
      link.preferredFramesPerSecond = 60
    #endif
    self.link = link
    link.isPaused = !active
    link.add(to: .main, forMode: .common)
  }
  func stop() {
    #if canImport(MetalFX)
      discardFX()
    #endif
    link?.invalidate()
    link = nil
    if let game {
      arcgame_close(game)
      self.game = nil
    }
    prepared = false
    timestamp = 0
    refresh = true
    waiting = false
  }
  @objc func drawFrame(_ link: CADisplayLink) {
    guard active, window != nil, let deck, bounds.width > 8, bounds.height > 8,
      let metal = layer as? CAMetalLayer
    else { return }
    if deck.idleTest && prepared {
      deck.testFrame += 1
      switch deck.testFrame {
      case 29: deck.action(8192)
      case 42: deck.quality = .native
      case 55: deck.quality = .economy
      case 68: deck.action(2)
      default: break
      }
    }
    if previousQuality != deck.quality {
      previousQuality = deck.quality
      refresh = true
      timestamp = 0
      deck.fxStatus = deck.quality == .economy ? "简易阴影" : ""
      #if canImport(MetalFX)
        discardFX()
      #endif
    }
    let cap = deck.quality.pixels
    #if targetEnvironment(simulator)
      let rate = deck.simulationRate
    #else
      // All presets target 60 real frames. Economy saves GPU work per frame.
      let rate = 60
    #endif

    let ratio = min(max(1, traitCollection.displayScale), cap / max(bounds.width, bounds.height))
    let w = 2 * UInt32(bounds.width * ratio / 2)
    let h = 2 * UInt32(bounds.height * ratio / 2)
    if link.preferredFramesPerSecond != rate { link.preferredFramesPerSecond = rate }
    #if canImport(MetalFX)
      // Native and economy render straight to the drawable. Only balanced
      // needs a second color target, for spatial upscaling.
      if deck.quality == .balanced {
        let input = CGSize(width: Int(w), height: Int(h))
        let target = targetSize()
        if target.width > input.width && target.height > input.height {
          let plan = Plan(input: input, output: target)
          if attempted != plan {
            discardFX()
            attempted = plan
            if let device = metal.device ?? MTLCreateSystemDefaultDevice() {
              fx = FlightFX(device: device, input: input, output: target,
                            format: game == nil ? .bgra8Unorm_srgb : metal.pixelFormat)
            }
            refresh = true
          }
          if fx?.failed == true { fx = nil; refresh = true }
          if fx == nil && deck.fxStatus != "FX 回退" { deck.fxStatus = "FX 回退" }
        } else if attempted != nil {
          discardFX()
          deck.fxStatus = ""
          refresh = true
        }
      }
    #endif
    if game == nil {
      metal.isOpaque = true
      #if targetEnvironment(simulator)
        deck.profile?.engineStart = CACurrentMediaTime()
      #endif
      game = arcgame_open(Unmanaged.passUnretained(metal).toOpaque(), w, h, deck.input)
    }
    guard let game else {
      fail("Metal 初始化失败")
      return
    }
    if !prepared {
      switch arcgame_ready(game) {
      case 2: return
      case 1:
        prepared = true
        timestamp = 0
        if deck.idleTest { deck.testFrame += 1 }
      default:
        fail("无法准备飞行场景")
        return
      }
    }
    let starting = timestamp == 0 || waiting
    let elapsed = Float(max(0, link.timestamp - timestamp))
    // The previous callback may include a synchronous terrain load. Only
    // that interval is capped. Ordinary flight uses the full display delta.
    let dt = starting ? 0 : (afterLoad ? min(elapsed, 1 / Float(rate)) : elapsed)
    afterLoad = false
    timestamp = link.timestamp
    var req = deck.snapshot(width: w, height: h, dt: dt)
    let changed =
      req.preset != 0 || req.seek != 0 || req.period != 0 || req.flags != 0 || req.tapX >= 0 || req.throttle >= 0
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
    if !redraw {
      if deck.debugging { deck.sample(0, drawn: false) }
      return
    }
    if deck.debugging || deck.verify { req.flags |= 1 << 28 }
    if deck.pausedStill || waiting { req.dt = 0 }
    #if targetEnvironment(simulator)
      if deck.profile != nil && !deck.args.contains("--stream-real-clock") {
        req.dt = deck.frame == 0 || waiting ? 0 : 1.0 / Float(rate)
      }
      let start = deck.profile == nil ? 0 : CACurrentMediaTime()
    #endif
    let out: ArcInfo
    #if canImport(MetalFX)
      if let fx {
        if metal.drawableSize != fx.output { metal.drawableSize = fx.output }
        var frame = ArcFXFrame()
        out = arcgame_draw_fx(game, req, &frame)
        if out.status == 1 {
          if fx.submit(frame, metal) {
            let status = "空间超分 → \(Int(fx.output.width))×\(Int(fx.output.height))"
            if deck.fxStatus != status { deck.fxStatus = status }
          } else {
            self.fx = nil
            deck.fxStatus = "FX 回退"
          }
        }
      } else { out = arcgame_draw(game, req) }
    #else
      out = arcgame_draw(game, req)
    #endif
    #if targetEnvironment(simulator)
      if let profile = deck.profile {
        profile.record(out, req, start, CACurrentMediaTime(), to: deck.report)
      }
    #endif
    if out.status == 2 {
      if req.period != 0 && prepared {
        deck.loadingPeriod = FlightChoice.names[Int(req.period) - 1]
        prepared = false
      }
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
    if out.status == 1 {
      if deck.loadingPeriod != nil { deck.loadingPeriod = nil }
      if deck.debugging || deck.verify { deck.sample(arcgame_gpu_us(game), drawn: true) }
      let stationJump = deck.info.camera != out.camera && (out.camera >= 8 || deck.info.camera >= 8)
      afterLoad = starting || req.preset != 0 || req.seek != 0 || stationJump
      deck.received(out, timestamp, req)
    }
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
