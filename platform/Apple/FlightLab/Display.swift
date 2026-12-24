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
          + "\(arcgame_metric(0)),\(arcgame_metric(1)),\(arcgame_metric(2)),\(out.pressed),\(arcgame_metric(3)),\(arcgame_metric(4))"
      )
      waits = 0
      if rows.count == count {
        let header = "frame,preset,camera,tick,width,height,interval_us,draw_us,retries,peak_rss_bytes,startup_us,cpu_us,gpu_ticks,footprint_bytes,rss_bytes,submit_wait_ns,aa_ns,color_ns,flags,world_triangles,critical_missing\n"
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
  @Published var debugging = ProcessInfo.processInfo.arguments.contains("--debug-hud")
  @Published var readings = "FPS —  CPUΣ —\nGPU —"
  private var meter = FlightMeter()
  func toggleMeter() {
    meter = FlightMeter()
    readings = "FPS —  CPUΣ —\nGPU —"
    debugging.toggle()
  }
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
  @Published var quality =
    DetailLevel(rawValue: UserDefaults.standard.string(forKey: "skyarc.detail") ?? "")
    ?? .balanced
  {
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
      return quality == .economy ? 30 : 60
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
    if args.contains("--fine") { quality = .fine }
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
    if args.contains("--night") { setTime(2) } else if args.contains("--dusk") { setTime(1) }
    if args.contains("--console") { action(512) }
  }
  func setRange(_ level: UInt32, save: Bool = true) {
    input.flags = (input.flags & ~(3 << 25)) | (1 << 27) | ((level & 3) << 25)
    if save { UserDefaults.standard.set(Int(level & 3), forKey: "skyarc.visibility") }
  }
  func setTime(_ index: Int) {
    let night: UInt32 = 1 << 31
    let selection: UInt32 = index == 0 ? (night | 16) : (index == 1 ? 16 : night)
    input.flags = (input.flags & ~(night | 16)) | selection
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
  private var resumed = false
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
      link.preferredFramesPerSecond = deck?.simulationRate ?? 60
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
      case 42: deck.quality = .fine
      case 55: deck.quality = .economy
      case 68: deck.action(2)
      default: break
      }
    }
    let cap = deck.quality.pixels
    #if targetEnvironment(simulator)
      let rate = deck.simulationRate
    #else
      let rate = deck.quality == .economy ? 30 : 60
    #endif
    if link.preferredFramesPerSecond != rate { link.preferredFramesPerSecond = rate }
    let ratio = min(max(1, traitCollection.displayScale), cap / max(bounds.width, bounds.height))
    let w = 2 * UInt32(bounds.width * ratio / 2)
    let h = 2 * UInt32(bounds.height * ratio / 2)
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
    let resetClock = timestamp == 0 || waiting
    let elapsed = Float(max(0, link.timestamp - timestamp))
    // The first drawable can stall until the next display callback. Never
    // feed that backlog to the simulation as a burst of catch-up ticks.
    let dt = resetClock ? 0 : (resumed ? min(elapsed, 1 / Float(rate)) : elapsed)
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
    let out = arcgame_draw(game, req)
    #if targetEnvironment(simulator)
      if let profile = deck.profile {
        profile.record(out, req, start, CACurrentMediaTime(), to: deck.report)
      }
    #endif
    if out.status == 3 {
      prepared = false
      waiting = true
      refresh = true
      timestamp = 0
      return
    }
    if out.status == 2 {
      let clock = req.flags & ((1 << 31) | 16)
      if clock != 0 && prepared {
        deck.loadingPeriod = clock == 16 ? "黄昏" : (clock == (1 << 31) ? "夜晚" : "白天")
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
      resumed = resetClock || req.seek > 0 || req.preset > 0 || deck.info.camera != out.camera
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
// The sun has two fixed positions. Build a temporary Metal triangle acceleration
// structure during loading and keep only the chosen sun and sky visibility per vertex.
// No synchronous Metal work occurs in the interactive draw loop.
@_cdecl("arc_bake_city")
public func arcBakeCity(_ blockers: UnsafeRawPointer, _ triangleCount: UInt32,
                        _ vertices: UnsafeRawPointer, _ vertexCount: UInt32,
                        _ output: UnsafeMutableRawPointer, _ day: UInt32) -> Int32 {
  return autoreleasepool {
    guard let device = MTLCreateSystemDefaultDevice(), device.supportsRaytracing,
          let queue = device.makeCommandQueue(), triangleCount > 0, vertexCount > 0
    else { return 0 }
    #if os(iOS)
      guard device.supportsFamily(.apple9) else { return 0 }
    #endif
    let source = """
    #include <metal_stdlib>
    #include <metal_raytracing>
    using namespace metal;
    using namespace metal::raytracing;
    kernel void skyVisibility(primitive_acceleration_structure city [[buffer(0)]],
                              device const packed_float3 *points [[buffer(1)]],
                              device uchar4 *light [[buffer(2)]],
                              uint i [[thread_position_in_grid]]) {
      float3 origin = float3(points[i]);
      intersector<triangle_data> query;
      query.accept_any_intersection(true);
      query.assume_geometry_type(geometry_type::triangle);
      // Daytime direct shadows come from the static atlas. Retain sky occlusion.
      const uint firstRay = \(day == 1 ? 2 : 1)u;
      float3 directions[6] = {float3(.63,.92,.42), float3(-.46,.162,-1.),
        float3(.83,1.,.35),float3(-.83,1.,-.35),float3(-.35,1.,.83),float3(.35,1.,-.83)};
      uchar4 mask = uchar4(0);
      for (uint k=firstRay; k<6; ++k) {
        ray r(origin,normalize(directions[k]),0.36f,k<2 ? 1050.f : 48.f);
        auto hit = query.intersect(r,city);
        if (hit.type == intersection_type::triangle) {
          if (k==0) mask.x=255;
          else if (k==1) mask.y=255;
          else mask.z+=63;
        }
      }
      light[i]=mask;
    }
    """
    do {
      let library = try device.makeLibrary(source: source, options: nil)
      guard let fn = library.makeFunction(name: "skyVisibility"),
            let positions = device.makeBuffer(bytes: blockers, length: Int(triangleCount)*36,
                                              options: .storageModeShared) else { return 0 }
      let pipeline = try device.makeComputePipelineState(function: fn)
      let mesh = MTLAccelerationStructureTriangleGeometryDescriptor()
      mesh.vertexBuffer = positions
      mesh.vertexFormat = .float3
      mesh.vertexStride = 12
      mesh.triangleCount = Int(triangleCount)
      mesh.opaque = true
      let desc = MTLPrimitiveAccelerationStructureDescriptor()
      desc.geometryDescriptors = [mesh]
      desc.usage = .preferFastBuild
      let sizes = device.accelerationStructureSizes(descriptor: desc)
      let batch = min(262144, Int(vertexCount))
      guard sizes.accelerationStructureSize + sizes.buildScratchBufferSize < 128*1024*1024,
            let scene = device.makeAccelerationStructure(size: sizes.accelerationStructureSize),
            let scratch = device.makeBuffer(length: max(sizes.buildScratchBufferSize,256), options: .storageModePrivate),
            let points = device.makeBuffer(length: 12 * batch, options: .storageModeShared),
            let result = device.makeBuffer(length: 4 * batch, options: .storageModeShared),
            let cmd = queue.makeCommandBuffer(),
            let build = cmd.makeAccelerationStructureCommandEncoder() else { return 0 }
      build.build(accelerationStructure: scene, descriptor: desc, scratchBuffer: scratch, scratchBufferOffset: 0)
      build.endEncoding()
      cmd.commit()
      cmd.waitUntilCompleted()
      guard cmd.status == .completed else { return 0 }
      for start in stride(from: 0, to: Int(vertexCount), by: batch) {
        let count = min(batch, Int(vertexCount)-start)
        points.contents().copyMemory(from: vertices.advanced(by: start*12), byteCount: 12*count)
        guard let work = queue.makeCommandBuffer(), let pass = work.makeComputeCommandEncoder() else { return 0 }
        pass.setComputePipelineState(pipeline)
        pass.setAccelerationStructure(scene, bufferIndex: 0)
        pass.setBuffer(points, offset: 0, index: 1)
        pass.setBuffer(result, offset: 0, index: 2)
        pass.dispatchThreads(MTLSize(width: count, height: 1, depth: 1),
                             threadsPerThreadgroup: MTLSize(width: pipeline.threadExecutionWidth, height: 1, depth: 1))
        pass.endEncoding()
        work.commit()
        work.waitUntilCompleted()
        guard work.status == .completed else { return 0 }
        output.advanced(by: start*4).copyMemory(from: result.contents(), byteCount: 4*count)
      }
      return 1
    } catch {
      NSLog("SkyArc Metal RT unavailable %@", error.localizedDescription)
      return 0
    }
  }
}
#endif
