#if os(visionOS)
  import SwiftUI
  import ARKit
  import CompositorServices
  import GameController
  import Metal
  import QuartzCore
  import simd

  private let launchArgs = ProcessInfo.processInfo.arguments
  private func option(_ name: String) -> UInt32? {
    guard let i = launchArgs.firstIndex(of: name), i + 1 < launchArgs.count else { return nil }
    return UInt32(launchArgs[i + 1])
  }
  private func seconds(_ time: LayerRenderer.Clock.Instant) -> TimeInterval {
    let parts = LayerRenderer.Clock.Instant.epoch.duration(to: time).components
    return Double(parts.seconds) + Double(parts.attoseconds) * 1e-18
  }
  private func trace(_ msg: String) {
    if let token = option("--trace") {
      NSLog("SkyArcXR %@", msg)
      let file = URL.documentsDirectory.appending(path: "immersive-\(token).log")
      if !FileManager.default.fileExists(atPath: file.path) {
        FileManager.default.createFile(atPath: file.path, contents: nil)
      }
      guard let h = try? FileHandle(forWritingTo: file) else { return }
      defer { try? h.close() }
      _ = try? h.seekToEnd()
      try? h.write(contentsOf: Data((msg + "\n").utf8))
    }
  }

  private struct FlightConfig: CompositorLayerConfiguration {
    func makeConfiguration(
      capabilities caps: LayerRenderer.Capabilities,
      configuration c: inout LayerRenderer.Configuration
    ) {
      c.isFoveationEnabled = false
      let layouts = caps.supportedLayouts(options: [])
      if layouts.contains(.dedicated) {
        c.layout = .dedicated
      } else if layouts.contains(.layered) {
        c.layout = .layered
      } else {
        c.layout = .shared
      }
      let colors: [MTLPixelFormat]
      if #available(visionOS 26.0, *) {
        colors = caps.supportedColorFormats(options: [])
      } else {
        colors = caps.supportedColorFormats
      }
      if colors.contains(.bgra8Unorm_srgb) { c.colorFormat = .bgra8Unorm_srgb }
      c.depthFormat = .depth32Float
      c.defaultDepthRange = SIMD2<Float>(50000, max(caps.supportedMinimumNearPlaneDistance, 0.04))
    }
  }

  @main struct SkyArc: App {
    @StateObject private var room = Room()
    var body: some Scene {
      WindowGroup(id: "hangar") { Hangar(room: room) }
        .defaultSize(width: 740, height: 530)
        .windowResizability(.contentSize)
      ImmersiveSpace(id: "flight") {
        CompositorLayer(configuration: FlightConfig()) { layer in
          room.bind(layer)
        }
      }.immersionStyle(selection: .constant(.full), in: .full)
        .upperLimbVisibility(.hidden)
    }
  }

  @MainActor private final class Room: ObservableObject {
    @Published var scene: UInt32 = option("--preset") ?? 1
    @Published var daylight = !launchArgs.contains("--dusk")
    @Published var manual = launchArgs.contains("--manual")
    @Published var busy = false
    @Published var problem = ""
    var returned: (@MainActor (String) -> Void)?
    var attempted = false
    private var owner: VRLoop?
    func bind(_ layer: LayerRenderer) {
      guard owner == nil else { return }
      let input = PilotCommands()
      layer.onSpatialEvent = { [weak input] events in input?.receive(events) }
      let run = VRLoop(layer: layer, input: input, preset: scene, day: daylight, manual: manual)
      owner = run
      run.start { [weak self, weak run] message in
        guard let self, run === self.owner else { return }
        self.owner = nil
        self.busy = false
        self.problem = message == "system" ? "" : message
        let action = self.returned
        self.returned = nil
        action?(message)
      }
    }
  }
  private struct Hangar: View {
    @ObservedObject var room: Room
    @Environment(\.openImmersiveSpace) private var enter
    @Environment(\.dismissImmersiveSpace) private var leave
    @Environment(\.openWindow) private var show
    @Environment(\.dismissWindow) private var close
    private let flights: [(UInt32, String, String)] = [
      (1, "掠海", "water.waves"), (2, "起飞", "airplane.departure"), (3, "进近", "airplane.arrival"),
      (5, "海岸", "map"), (11, "云海", "cloud"), (12, "跨音速", "wind"),
    ]
    private func launch() async {
      guard !room.busy else { return }
      room.busy = true
      room.problem = ""
      trace("opening immersive scene \(room.scene)")
      let showAgain = show
      let dismiss = leave
      room.returned = { message in
        showAgain(id: "hangar")
        if message != "system" {
          Task { await dismiss() }
        }
      }
      switch await enter(id: "flight") {
      case .opened:
        if room.busy { close(id: "hangar") }
        trace("opened")
      case .userCancelled:
        room.busy = false
        room.returned = nil
        trace("cancelled")
      default:
        room.problem = "系统未能打开沉浸空间，请关闭其他沉浸应用后重试。"
        room.busy = false
        room.returned = nil
        trace("open-error")
      }
    }
    var body: some View {
      VStack(alignment: .leading, spacing: 20) {
        HStack {
          Label("SKYARC   /   ARC 07", systemImage: "airplane").tracking(2).font(.headline)
            .foregroundStyle(.mint)
          Spacer()
          Button {
            room.manual.toggle()
          } label: {
            Label(
              room.manual ? "手动驾驶" : "回放 · 可接管",
              systemImage: room.manual ? "gamecontroller" : "play.circle")
          }.accessibilityIdentifier("StartMode")
          Button {
            room.daylight.toggle()
          } label: {
            Label(room.daylight ? "日间" : "黄昏", systemImage: room.daylight ? "sun.max" : "sunset")
          }
        }
        Text("沉浸飞行").font(.system(size: 42, weight: .bold))
        Text("坐好，面向正前方。进入后可转头环视，或前倾查看仪表。").font(.title3).foregroundStyle(.secondary)
        HStack {
          ForEach(flights, id: \.0) { trip in
            Button {
              room.scene = trip.0
            } label: {
              VStack(spacing: 10) {
                Image(systemName: trip.2).font(.title2)
                Text(trip.1).font(.headline)
              }.frame(width: 84, height: 78)
            }.buttonBorderShape(.roundedRectangle(radius: 22))
              .foregroundStyle(room.scene == trip.0 ? Color.black : .white).tint(
                room.scene == trip.0 ? .mint : .black.opacity(0.24)
              )
              .accessibilityIdentifier("Route-\(trip.0)")
          }
        }
        Text("看向仪表捏合翻页，捏合空白处暂停。右手拖动操纵，左手上下调推力。捏住 1 秒松开回正，满 2 秒松开返回。")
          .font(.body).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        if !room.problem.isEmpty && room.problem != "system" {
          Text(room.problem).foregroundStyle(.orange)
        }
        Button {
          Task { await launch() }
        } label: {
          Label(room.busy ? "正在进入座舱…" : "进入沉浸座舱", systemImage: "visionpro").font(.title3.bold())
            .frame(maxWidth: .infinity, minHeight: 46)
        }.foregroundStyle(.black).tint(.mint).disabled(room.busy).accessibilityIdentifier(
          "EnterCockpit")
      }.frame(width: 660).padding(36)
        .task {
          if launchArgs.contains("--enter") && !room.attempted {
            room.attempted = true
            #if targetEnvironment(simulator)
              if launchArgs.contains("--tour") { try? await Task.sleep(for: .seconds(3.2)) }
            #endif
            await launch()
          }
        }
    }
  }

  // The presentation pass samples real, independent color and reverse-Z depth.
  // The native layer viewport (and texture slice) can differ for each eye.
  private final class Present {
    let queue: MTLCommandQueue
    private let pipeline: MTLRenderPipelineState
    private let depth: MTLDepthStencilState
    init(_ layer: LayerRenderer) throws {
      let device = layer.device
      guard let q = device.makeCommandQueue() else { throw FlightError.metal }
      queue = q
      let source = """
        #include <metal_stdlib>
        using namespace metal;
        struct V {float4 clip [[position]];float2 uv;};
        vertex V fullscreen(uint i [[vertex_id]]) {
            float2 q=float2((i<<1)&2,i&2);
            return {float4(q*2.-1.,0.,1.),float2(q.x,1.-q.y)};
        }
        struct Output {float4 color [[color(0)]];float depth [[depth(any)]];};
        fragment Output resolve(V in [[stage_in]],texture2d<float> color [[texture(0)]],
                       depth2d<float> depth [[texture(1)]]) {
            constexpr sampler linearSampler(address::clamp_to_edge,filter::linear);
            constexpr sampler nearSampler(address::clamp_to_edge,filter::nearest);
            return {float4(color.sample(linearSampler,in.uv).rgb,1.),depth.sample(nearSampler,in.uv)};
        }
        """
      let lib = try device.makeLibrary(source: source, options: nil)
      let p = MTLRenderPipelineDescriptor()
      p.vertexFunction = lib.makeFunction(name: "fullscreen")
      p.fragmentFunction = lib.makeFunction(name: "resolve")
      p.colorAttachments[0].pixelFormat = layer.configuration.colorFormat
      p.depthAttachmentPixelFormat = layer.configuration.depthFormat
      pipeline = try device.makeRenderPipelineState(descriptor: p)
      let desc = MTLDepthStencilDescriptor()
      desc.depthCompareFunction = .always
      desc.isDepthWriteEnabled = true
      guard let state = device.makeDepthStencilState(descriptor: desc) else {
        throw FlightError.metal
      }
      depth = state
    }
    func encode(_ d: LayerRenderer.Drawable, _ textures: [LayerTextures]) throws {
      guard let cmd = queue.makeCommandBuffer() else { throw FlightError.metal }
      cmd.label = "SkyArc immersive pair"
      var seen = Set<Int>()
      for (i, view) in d.views.enumerated() {
        let map = view.textureMap
        let slot = map.textureIndex
        let slice = map.sliceIndex
        let clear = seen.insert(slot * 8 + slice).inserted
        let pass = MTLRenderPassDescriptor()
        let color = pass.colorAttachments[0]!
        color.texture = d.colorTextures[slot]
        color.slice = slice
        color.loadAction = clear ? .clear : .load
        color.clearColor = MTLClearColorMake(0.01, 0.022, 0.03, 1)
        color.storeAction = .store
        let z = pass.depthAttachment!
        z.texture = d.depthTextures[slot]
        z.slice = slice
        z.loadAction = clear ? .clear : .load
        z.storeAction = .store
        z.clearDepth = 0
        if textures.isEmpty {
          guard let empty = cmd.makeRenderCommandEncoder(descriptor: pass) else {
            throw FlightError.metal
          }
          empty.endEncoding()
          continue
        }
        guard let c = textures[i].color, let depthPtr = textures[i].depth,
          let source = Unmanaged<AnyObject>.fromOpaque(c).takeUnretainedValue() as? MTLTexture,
          let depthSource = Unmanaged<AnyObject>.fromOpaque(depthPtr).takeUnretainedValue()
            as? MTLTexture,
          let enc = cmd.makeRenderCommandEncoder(descriptor: pass)
        else { throw FlightError.metal }
        enc.setViewport(map.viewport)
        enc.setDepthStencilState(depth)
        enc.setRenderPipelineState(pipeline)
        enc.setFragmentTexture(source, index: 0)
        enc.setFragmentTexture(depthSource, index: 1)
        enc.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        enc.endEncoding()
      }
      d.encodePresent(commandBuffer: cmd)
      cmd.addCompletedHandler { finished in
        if let error = finished.error { trace("gpu-error \(error)") }
      }
      cmd.commit()
    }
  }
  private enum FlightError: Error { case metal, device, views, tracking }

  // Spatial events arrive on the main actor. The render thread drains the
  // mailbox once per frame. Pilot inputs do not depend on a live SwiftUI view.
  private final class PilotCommands: @unchecked Sendable {
    private let lock = NSLock()
    private var state = ArcInput()
    private var reference = matrix_identity_float4x4
    private var center = false
    private var leaving = false
    private var lever: Float = 0
    private var latch: UInt32 = 0
    private struct Pinch {
      var start: TimeInterval
      var hand: SIMD3<Float>?
      var action: UInt32
      var power: Float
      var moved = false
      var left: Bool
    }
    private var pinches: [SpatialEventCollection.Event.ID: Pinch] = [:]
    init() {
      state.throttle = -1
      state.tapX = -1
    }
    func suspend() {
      lock.lock()
      defer { lock.unlock() }
      pinches.removeAll()
      state = ArcInput()
      state.tapX = -1
      state.throttle = -1
      latch = 0
    }
    func setBasis(_ transform: simd_float4x4, throttle: Float) {
      lock.lock()
      defer { lock.unlock() }
      reference = transform
      lever = throttle
    }
    @MainActor func receive(_ events: SpatialEventCollection) {
      lock.lock()
      defer { lock.unlock() }
      for event in events {
        if event.phase == .cancelled {
          if let p = pinches.removeValue(forKey: event.id), !p.left {
            state.pitch = 0
            state.roll = 0
          }
          continue
        }
        let device = event.inputDevicePose?.pose3D.position
        let hand = device.map { pos in
          let p = reference * SIMD4<Float>(Float(pos.x), Float(pos.y), Float(pos.z), 1)
          return SIMD3<Float>(p.x, p.y, p.z)
        }
        if pinches[event.id] == nil, let ray = event.selectionRay {
          let o =
            reference
            * SIMD4<Float>(Float(ray.origin.x), Float(ray.origin.y), Float(ray.origin.z), 1)
          let v =
            reference
            * SIMD4<Float>(
              Float(ray.direction.x), Float(ray.direction.y), Float(ray.direction.z), 0)
          let action = arcvr_action(o.x, o.y, o.z, v.x, v.y, v.z)
          pinches[event.id] = Pinch(
            start: CACurrentMediaTime(), hand: hand, action: action, power: lever,
            left: event.chirality == .left || (event.chirality == nil && v.x < -0.22))
        }
        guard var p = pinches[event.id] else { continue }
        if let a = p.hand, let b = hand, event.phase == .active {
          let delta = b - a
          if p.moved || simd_length(delta) > 0.018 {
            p.moved = true
            state.flags |= 8
            if p.left {
              state.throttle = min(1.2, max(0, p.power + delta.y * 5.5))
            } else {
              state.pitch = min(1, max(-1, -delta.y * 7))
              state.roll = min(1, max(-1, delta.x * 7))
            }
          }
        }
        if event.phase == .ended {
          pinches[event.id] = nil
          if !p.left {
            state.pitch = 0
            state.roll = 0
          }
          if p.moved { continue }
          let duration = CACurrentMediaTime() - p.start
          if duration >= 2 {
            leaving = true
            continue
          }
          if duration >= 1 {
            center = true
            continue
          }
          state.flags |= p.action
        } else {
          pinches[event.id] = p
        }
      }
    }
    func sample(dt: Float) -> (ArcInput, Bool, Bool) {
      lock.lock()
      defer { lock.unlock() }
      var input = state
      var reset = center
      state.flags = 0
      state.throttle = -1
      center = false
      if let pad = GCController.current?.extendedGamepad {
        func axis(_ n: Float) -> Float { abs(n) < 0.11 ? 0 : n }
        let x = axis(pad.leftThumbstick.xAxis.value)
        let y = axis(pad.leftThumbstick.yAxis.value)
        let rudder = axis(pad.rightThumbstick.xAxis.value)
        let throttle = axis(pad.rightThumbstick.yAxis.value)
        if abs(x) + abs(y) + abs(rudder) + abs(throttle) > 0 {
          input.flags |= 8
          input.pitch = -y
          input.roll = x
          input.yaw = rudder
          if throttle != 0 {
            input.throttle = min(1.2, max(0, lever + throttle * min(0.05, dt) * 0.76))
          }
        }
        var bits: UInt32 = 0
        for (k, b) in [
          (2, pad.buttonA), (4, pad.buttonB), (128, pad.buttonX), (32, pad.buttonY),
          (16, pad.rightShoulder), (8, pad.leftShoulder),
        ] where b.isPressed { bits |= UInt32(k) }
        let edge = bits & ~latch
        input.flags |= edge
        reset = reset || edge & 32 != 0
        if pad.leftTrigger.isPressed { input.flags |= 1032 }
        if pad.rightTrigger.isPressed { input.flags |= 2056 }
        if pad.buttonMenu.isPressed && pad.buttonY.isPressed { leaving = true }
        latch = bits
      } else {
        latch = 0
      }
      return (input, reset, leaving)
    }
  }

  private final class VRLoop: @unchecked Sendable {
    let layer: LayerRenderer
    let input: PilotCommands
    let preset: UInt32
    let day: Bool
    let manual: Bool
    let tracking = WorldTrackingProvider()
    let session = ARKitSession()
    var center: simd_float4x4?
    var previous: TimeInterval?
    var lastPose: simd_float4x4?
    var lossStart: TimeInterval?
    var serial = 0
    var latest = ArcInfo()
    var stop = false
    var started = false
    #if targetEnvironment(simulator)
      let qa = launchArgs.contains("--vr-test")
      private var elapsed: Float = 0
      private var before: Float = 0
      private let tour = launchArgs.contains("--tour")
      private func demoHead(_ head: simd_float4x4) -> simd_float4x4 {
        func ease(_ a: Float, _ b: Float) -> Float {
          let v = max(0, min(1, (elapsed - a) / (b - a)))
          return v * v * (3 - 2 * v)
        }
        let wing = ease(1.6, 4.7) - ease(6.5, 9.3)
        let panel = ease(9.5, 11.6) - ease(15.0, 17.0)
        let lean = ease(11.7, 12.9) - ease(14.4, 15.8)
        let turn = simd_quatf(angle: 2.15 * wing, axis: [0, 1, 0])
        let pitch = simd_quatf(angle: -0.14 * wing - 0.42 * panel, axis: [1, 0, 0])
        var pose = head * simd_float4x4(turn * pitch)
        pose.columns.3 += SIMD4<Float>(-0.124 * wing, 0.116 * wing, -0.105 * lean, 0)
        return pose
      }
    #else
      let qa = false
    #endif
    init(layer: LayerRenderer, input: PilotCommands, preset: UInt32, day: Bool, manual: Bool) {
      self.layer = layer
      self.input = input
      self.preset = preset
      self.day = day
      self.manual = manual
    }
    func start(_ done: @escaping @MainActor (String) -> Void) {
      Task {
        if WorldTrackingProvider.isSupported {
          do {
            try await session.run([tracking])
            started = true
          } catch { trace("ARKit error \(error)") }
        }
        trace(
          "tracking provider \(started) views \(layer.properties.viewCount) layout \(layer.configuration.layout.rawValue)"
        )
        #if !targetEnvironment(simulator)
          if !started {
            await done("无法启动头部跟踪，请检查空间状态。")
            return
          }
        #endif
        let worker = Thread {
          var message = ""
          defer {
            self.session.stop()
            trace("ended frames \(self.serial) \(message)")
            let status = message
            Task { @MainActor in done(status) }
          }
          do {
            try self.run()
            if !self.stop { message = "system" }
          } catch FlightError.tracking { message = "暂时无法跟踪头部。请面向前方，重新进入座舱。" } catch {
            trace("fatal \(error)")
            message = "沉浸渲染已停止，请重新进入座舱。"
          }
        }
        worker.name = "SkyArc.Stereo"
        worker.qualityOfService = .userInteractive
        worker.start()
      }
    }
    private func run() throws {
      let display = try Present(layer)
      #if targetEnvironment(simulator)
        let width: UInt32 = 1600
        let height: UInt32 = 960
      #else
        let width: UInt32 = 1536
        let height: UInt32 = 1536
      #endif
      guard
        let game = arcvr_open(
          Unmanaged.passUnretained(display.queue as AnyObject).toOpaque(), width, height)
      else { throw FlightError.device }
      defer { arcvr_close(game) }
      trace("renderer ready \(width) x \(height)")
      while !stop && layer.state != .invalidated {
        if layer.state == .paused {
          input.suspend()
          previous = nil
          center = nil
          lastPose = nil
          layer.waitUntilRunning()
          continue
        }
        try autoreleasepool { try frame(game, display, width, height) }
      }
    }
    #if targetEnvironment(simulator)
      // The simulator commonly exposes a single view. In an explicit QA run,
      // exercise two projections at the same frozen tick and read back the
      // actual Metal surfaces. No capture, test pose or wait in device builds.
      private func probe(
        _ game: UnsafeMutableRawPointer, _ display: Present, _ d: LayerRenderer.Drawable,
        _ input: ArcInput, _ tick: UInt32, _ token: UInt32
      ) throws {
        let projection = d.computeProjection(convention: .rightUpBack, viewIndex: 0)
        var l = d.views[0].transform
        var r = l
        l.columns.3.x -= 0.032
        r.columns.3.x += 0.032
        let head = simd_float4x4(simd_quatf(angle: -0.14, axis: [1, 0, 0]))
        let pair = [head, l, projection, r, projection]
        var images = [LayerTextures(), LayerTextures()]
        let info = pair.withUnsafeBytes { buf in
          arcvr_render(game, input, buf.baseAddress, 2, 0, &images)
        }
        guard info.status == 1, info.tick == tick, info.camera == 7,
          images[0].color != images[1].color, images[0].depth != images[1].depth,
          let cmd = display.queue.makeCommandBuffer(), let enc = cmd.makeBlitCommandEncoder()
        else { throw FlightError.views }
        var dumps: [(URL, MTLBuffer)] = []
        for (side, t) in zip(["L", "R"], images) {
          for (ext, raw) in [("rgba", t.color), ("depth", t.depth)] {
            guard let raw,
              let tex = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as? MTLTexture,
              tex.pixelFormat == (ext == "rgba" ? .rgba8Unorm_srgb : .depth32Float),
              let buf = display.queue.device.makeBuffer(
                length: 4 * tex.width * tex.height, options: .storageModeShared)
            else { throw FlightError.metal }
            enc.copy(
              from: tex, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(),
              sourceSize: MTLSize(width: tex.width, height: tex.height, depth: 1), to: buf,
              destinationOffset: 0,
              destinationBytesPerRow: tex.width * 4,
              destinationBytesPerImage: tex.width * tex.height * 4)
            dumps.append(
              (URL.documentsDirectory.appending(path: "test-\(token)-\(side).\(ext)"), buf))
          }
        }
        enc.endEncoding()
        cmd.commit()
        cmd.waitUntilCompleted()
        guard cmd.status == .completed else { throw FlightError.metal }
        for (path, b) in dumps {
          try Data(bytes: b.contents(), count: b.length).write(to: path, options: .atomic)
        }
        trace(
          "pair QA tick \(info.tick) width \(input.width) height \(input.height) ipd 0.064 fx \(projection.columns.0.x) depthA \(projection.columns.2.z) depthB \(projection.columns.3.z)"
        )
      }
    #endif
    private func frame(
      _ game: UnsafeMutableRawPointer, _ display: Present, _ width: UInt32, _ height: UInt32
    ) throws {
      guard let f = layer.queryNextFrame(), let timing = f.predictTiming() else {
        Thread.sleep(forTimeInterval: 0.001)
        return
      }
      f.startUpdate()
      f.endUpdate()
      LayerRenderer.Clock().wait(until: timing.optimalInputTime)
      f.startSubmission()
      defer { f.endSubmission() }
      let drawables: [LayerRenderer.Drawable]
      if #available(visionOS 26.0, *) {
        drawables = f.queryDrawables()
      } else {
        drawables = f.queryDrawable().map { [$0] } ?? []
      }
      guard let first = drawables.first else { return }
      let t = seconds(first.frameTiming.presentationTime)
      let dt = Float(max(0, t - (previous ?? t)))
      var (command, reset, leave) = input.sample(dt: dt)
      if leave { stop = true }
      command.dt = dt
      if latest.pressed & 32 != 0 && latest.pressed & 1 != 0 && command.flags & 2 != 0 {
        command.flags = (command.flags & ~2) | 8
        command.preset = preset
        command.dt = 0
      }
      command.width = width
      command.height = height
      if serial == 0 {
        command.preset = preset
        command.seek = option("--seek") ?? 0
        if !day { command.flags |= 16 }
        if manual { command.flags |= 8 }
        if launchArgs.contains("--freeze") || qa { command.flags |= 2 }
      }
      #if targetEnvironment(simulator)
        if tour {
          before = elapsed
          elapsed += min(dt, 0.08)
          for (time, flag) in [
            (Float(12.2), UInt32(8192)), (13.2, 16384), (14.55, 8192), (15.6, 16384),
          ] where before < time && elapsed >= time { command.flags |= flag }
        }
      #endif
      if qa && serial == 50 { command.flags |= 2 }
      if qa && serial == 58 {
        command.flags |= arcvr_action(0.082, 0.02, -0.105, -0.082, -0.317, -0.5075)
      }
      if qa && serial == 62 {
        command.flags |= 8
        command.roll = 0.3
      }
      var rendered = false
      for d in drawables {
        let stamp = seconds(d.frameTiming.presentationTime)
        let anchor = started ? tracking.queryDeviceAnchor(atTimestamp: stamp) : nil
        if let a = anchor, a.isTracked {
          d.deviceAnchor = a
          lastPose = a.originFromAnchorTransform
        }
        // Never advance the aeroplane under a lost tracking anchor.
        // Complete every acquired drawable, even during interruptions.
        guard let raw = lastPose, anchor?.isTracked == true else {
          try display.encode(d, [])
          previous = nil
          if lossStart == nil {
            lossStart = stamp
            input.suspend()
          }
          if stamp - (lossStart ?? stamp) > 2.5 { throw FlightError.tracking }
          continue
        }
        if lossStart != nil {
          command.dt = 0
          lossStart = nil
        }

        if center == nil || reset {
          center = raw.inverse
          reset = false
        }
        guard let origin = center else { continue }
        input.setBasis(origin, throttle: latest.throttle)
        var pose = origin * raw
        #if targetEnvironment(simulator)
          // Explicit test-only offsets after the tracked pose. Never used
          // during ordinary flight or in a device build.
          switch qa ? serial / 10 : Int(option("--pose") ?? 0) {
          case 1: pose.columns.3.z -= 0.105
          case 2:
            pose =
              pose * simd_float4x4(simd_quatf(angle: 2.15, axis: [0, 1, 0]))
              * simd_float4x4(simd_quatf(angle: -0.14, axis: [1, 0, 0]))
            pose.columns.3 += SIMD4<Float>(-0.124, 0.116, 0, 0)
          case 3: pose = pose * simd_float4x4(simd_quatf(angle: -0.42, axis: [1, 0, 0]))
          default: break
          }
          if tour { pose = demoHead(pose) }
        #endif
        let count = d.views.count
        guard count > 0, count <= 2 else { throw FlightError.views }
        var matrices = [pose]
        for index in 0..<count {
          matrices.append(d.views[index].transform)
          matrices.append(d.computeProjection(convention: .rightUpBack, viewIndex: index))
        }
        var textures = Array(repeating: LayerTextures(), count: count)
        let result = matrices.withUnsafeBytes { buf in
          arcvr_render(game, command, buf.baseAddress, UInt32(count), rendered ? 0 : 1, &textures)
        }
        if result.status == 2 {
          trace("unexpected projection")
          try display.encode(d, [])
          throw FlightError.views
        }
        guard result.status == 1 else { throw FlightError.device }
        try display.encode(d, textures)
        if !rendered && option("--trace") != nil
          && (serial == 0 || (qa && (serial % 10 == 0 || serial == 59)) || serial % 300 == 0)
        {
          let offset = simd_distance(
            d.views[0].transform.columns.3, d.views[count - 1].transform.columns.3)
          let split =
            count > 1 && textures[0].color != textures[1].color
            && textures[0].depth != textures[1].depth
          trace(
            "present \(serial) tick \(result.tick) views \(count) split \(split) ipd \(offset) tracked \(anchor?.isTracked ?? false) head \(pose.columns.3) front \(pose.columns.2) pages \(result.pages) state \(result.pressed) route \(result.preset)"
          )
        }
        #if targetEnvironment(simulator)
          if qa && !rendered && serial == 5, let token = option("--trace") {
            try probe(game, display, d, command, result.tick, token)
          }
        #endif
        latest = result
        rendered = true
      }
      if rendered {
        previous = t
        serial += 1
        if qa && serial == 75 { stop = true }
        #if targetEnvironment(simulator)
          if tour && elapsed >= 19.5 { stop = true }
        #endif
      }
    }
  }
#endif
