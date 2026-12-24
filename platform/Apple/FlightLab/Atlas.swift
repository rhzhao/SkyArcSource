#if os(iOS) || os(macOS)
  import SwiftUI
  import Metal
  import QuartzCore
  import Combine
  import UniformTypeIdentifiers

  @_silgen_name("atlas_open")
  private func openMap(
    _ layer: UnsafeMutableRawPointer, _ w: UInt32, _ h: UInt32, _ report: UnsafePointer<CChar>
  ) -> OpaquePointer?
  @_silgen_name("atlas_close")
  private func closeMap(_ ptr: OpaquePointer)
  @_silgen_name("atlas_floor")
  private func floorAt(_ x: Float, _ z: Float) -> Float
  @_silgen_name("atlas_gpu_us")
  private func gpuMicros(_ ptr: OpaquePointer) -> UInt32
  @_silgen_name("atlas_pending")
  private func mapPending(_ ptr: OpaquePointer, _ pump: UInt8, _ x: Float, _ y: Float, _ z: Float) -> UInt8
  @_silgen_name("atlas_draw")
  private func renderMap(
    _ ptr: OpaquePointer, _ w: UInt32, _ h: UInt32, _ period: UInt8,
    _ x: Float, _ y: Float, _ z: Float, _ yaw: Float, _ pitch: Float,
    _ fov: Float, _ time: Float, _ economy: UInt8, _ samples: UnsafeMutablePointer<Float>?,
    _ count: UInt32,
    _ fx: UnsafeMutablePointer<ArcFXFrame>?,
    _ isActive: @convention(c) (UnsafeMutableRawPointer?) -> Bool,
    _ context: UnsafeMutableRawPointer?
  ) -> Int32

  private let periodsOfDay = ["白天", "黄昏", "落日", "夜间"]
  let mint = Color(red: 0.36, green: 0.96, blue: 0.81)
  private let ink = Color(red: 0.034, green: 0.081, blue: 0.115)
  private let rad = Double.pi / 180
  private struct District: Identifiable {
    let id: Int
    let title: String
    let x, z, span: Double
  }
  private let districts = [
    District(id: 12, title: "歌剧院与南岸商业街", x: 1934, z: -2110, span: 415),
    District(id: 13, title: "市政厅与穹顶神殿", x: 1413, z: -2890, span: 410),
    District(id: 14, title: "东岸商务区", x: 3110, z: -3340, span: 890),
    District(id: 15, title: "北山铁路与隧道", x: 2480, z: -4800, span: 970),
    District(id: 16, title: "南湾高尔夫社区", x: 1138, z: -1740, span: 410),
    District(id: 17, title: "桥畔公寓与老石桥", x: 1845, z: -2390, span: 395),
    District(id: 18, title: "岛上高尔夫与滨河路", x: 2670, z: -2690, span: 670),
    District(id: 0, title: "西港与百年车站", x: 870, z: -3200, span: 930),
    District(id: 1, title: "工厂与艺术街区", x: 1155, z: -4100, span: 930),
    District(id: 2, title: "湖滨体育公园", x: 1840, z: -3540, span: 525),
    District(id: 3, title: "诺拉湖与绿廊", x: 2440, z: -3218, span: 1200),
    District(id: 4, title: "南岸游乐园", x: 2150, z: -2630, span: 490),
    District(id: 5, title: "诺拉古城与城墙", x: 1540, z: -2830, span: 880),
    District(id: 6, title: "度假岛跨海大桥", x: 500, z: -2225, span: 1110),
    District(id: 7, title: "古城雕像广场", x: 1606, z: -2793, span: 160),
    District(id: 8, title: "港区高架与老办公区", x: 1440, z: -4075, span: 510),
    District(id: 9, title: "北岸高楼与帆船码头", x: 2500, z: -3620, span: 500),
    District(id: 10, title: "北山瀑布与小湖", x: 3264, z: -4930, span: 460),
    District(id: 11, title: "南城购物中心与湖泊", x: 1640, z: -1890, span: 590),
  ]
  struct Camera: Codable, Equatable {
    var x = 1470.0, y = 1670.0, z = -720.0
    var yaw = 0.0, pitch = -36.0
    var lens: Double?  // Older bookmarks and annotations used a fixed 60° vertical FoV.
    var magnification: Double { min(8, max(0.65, lens ?? 1)) }
    var fov: Double { 2 * atan(tan(30 * rad) / magnification) }
    var heading: Double { yaw * rad }
    var tilt: Double { pitch * rad }
    var ground: Double { Double(floorAt(Float(x), Float(z))) }
    var altitude: Double { max(2, y - ground) }
    mutating func constrain() {
      x = min(24560, max(-24560, x))
      z = min(24560, max(-24560, z))
      y = min(30000, max(ground + 2, y))
      pitch = min(87, max(-89.9, pitch))
      yaw = (yaw.truncatingRemainder(dividingBy: 360) + 360).truncatingRemainder(dividingBy: 360)
    }
    mutating func move(_ dx: Double, _ dy: Double) {
      x += dx * cos(heading) + dy * sin(heading)
      z += dx * sin(heading) - dy * cos(heading)
      constrain()
    }
    mutating func pan(_ dx: Double, _ dy: Double, height: Double) {
      // At the centre of a tilted ground plane the vertical scale foreshortens
      // twice. Limit the compensation near the horizon to avoid runaway pans.
      let slope = max(0.5, -sin(tilt))
      let speed = altitude * 2 * tan(fov / 2) / max(1, height)
      move(-dx * speed, dy * speed / (slope * slope))
    }
    mutating func zoom(_ factor: Double) {
      lens = min(8, max(0.65, magnification / factor))
    }
    mutating func elevate(_ factor: Double) {
      y = ground + altitude * factor
      constrain()
    }
    fileprivate mutating func focus(_ d: District) {
      lens = nil
      x = d.x
      z = d.z + d.span * 0.86
      y = d.span * 0.90 + 45
      yaw = 0
      pitch = -46
      constrain()
    }
    func project(_ d: MapPoint, _ size: CGSize) -> CGPoint? {
      let dx = d.x - x
      let dz = d.z - z
      let dy = d.y - y
      let forward = dx * sin(heading) - dz * cos(heading)
      let depth = forward * cos(tilt) + dy * sin(tilt)
      guard depth > 1 else { return nil }
      let scale = Double(size.height) * 0.5 / tan(fov / 2) / depth
      let px = Double(size.width) / 2 + (dx * cos(heading) + dz * sin(heading)) * scale
      let py = Double(size.height) / 2 - (dy * cos(tilt) - forward * sin(tilt)) * scale
      return CGPoint(x: px, y: py)
    }
  }

  private struct Selection: Equatable {
    var period: Int
  }
  // A new lease for each foreground visit. Rust borrows it only during renderMap.
  // A job that began before backgrounding cannot become valid again on resume.
  private final class MapLease {
    private let lock = NSLock()
    private var valid = true
    var active: Bool { lock.lock(); defer { lock.unlock() }; return valid }
    func revoke() { lock.lock(); valid = false; lock.unlock() }
  }

  private final class Engine {
    var ptr: OpaquePointer?
    let layer = CAMetalLayer()
    let queue = DispatchQueue(label: "skyarc.atlas", qos: .userInitiated)
    private var fx: FlightFX?
    private var attempted: [CGSize] = []
    private var directPreview = false
    private var missedDrawables = 0
    private var retryAfter = 0.0
    private var retryCount = 0
    init() { layer.device = MTLCreateSystemDefaultDevice() }

    // Serial render queue only. A failed world is never used for picking or drawing again.
    func reset() {
      fx = nil
      attempted = []
      directPreview = false
      missedDrawables = 0
      retryAfter = 0
      retryCount = 0
      if let ptr { closeMap(ptr); self.ptr = nil }
    }
    private func deferFX() {
      // A system refusal while switching apps says nothing about FX support.
      if fx?.interrupted == true { resumeFX(); return }
      fx = nil
      retryCount += 1
      guard retryCount <= 5 else { retryAfter = .infinity; return }
      retryAfter = CACurrentMediaTime() + 0.15 * Double(1 << (retryCount - 1))
    }
    func resumeFX() {
      if retryAfter > 0 || fx?.failed == true {
        attempted = []
        fx = nil
        retryAfter = 0
        retryCount = 0
      }
    }

    func pendingTerrain(_ eye: Camera, pump: Bool) -> UInt8 {
      guard let ptr else { return 255 }
      let status = mapPending(ptr, pump ? 1 : 0, Float(eye.x), Float(eye.y), Float(eye.z))
      if status == 255 { return status }
      // Signal a final direct frame if the last upscale failed asynchronously.
      if fx?.failed == true { deferFX(); return 4 }
      return fx?.inFlight == true ? status | 2 : status
    }
    // Only accessed from the serial render queue. Retry unsupported plans only
    // after a quality or size change. Both paths use identical depth coordinates.
    func render(
      _ choice: Selection, _ economy: Bool, _ eye: Camera, _ time: Float, _ preview: Bool,
      _ input: CGSize, _ output: CGSize, _ samples: inout [Float], _ lease: MapLease
    ) -> Int32 {
      guard lease.active else { return -5 }
      let w = UInt32(input.width)
      let h = UInt32(input.height)
      if ptr == nil {
        ptr = MapTrace.shared.panicPath.withCString {
          openMap(Unmanaged.passUnretained(layer).toOpaque(), w, h, $0)
        }
      }
      guard let ptr else { return -2 }
      // Retain the scaler across drags. Only the output path changes in
      // economy preview, so a gesture cannot bypass the failure backoff.
      directPreview = preview && economy
      let plan =
        output.width > input.width && output.height > input.height
        ? [input, output] : []
      if fx?.failed == true { deferFX() }
      if !directPreview && (attempted != plan || (retryAfter > 0 && CACurrentMediaTime() >= retryAfter)) {
        if attempted != plan { retryCount = 0 }
        retryAfter = 0
        attempted = plan
        fx = nil
        if !plan.isEmpty, let device = layer.device {
          fx = FlightFX(device: device, input: input, output: output, format: layer.pixelFormat)
          MapTrace.shared.event(fx == nil ? "fxUnsupported" : "fxReady")
        }
      }
      let presenter = directPreview ? nil : fx
      var handles = ArcFXFrame()
      let code = samples.withUnsafeMutableBufferPointer { buffer in
        withUnsafeMutablePointer(to: &handles) { result in
          withExtendedLifetime(lease) {
            renderMap(
            ptr, w, h, UInt8(choice.period), Float(eye.x), Float(eye.y), Float(eye.z),
            Float(eye.heading), Float(eye.tilt), Float(eye.fov), time, (economy ? 1 : 0) | (preview ? 2 : 0),
            buffer.baseAddress, UInt32(buffer.count / 3), presenter == nil ? nil : result,
            { raw in
              guard let raw else { return false }
              return Unmanaged<MapLease>.fromOpaque(raw).takeUnretainedValue().active
            }, Unmanaged.passUnretained(lease).toOpaque())
          }
        }
      }
      guard lease.active else { return -5 }
      if let fx = presenter, code == 1 {
        if layer.drawableSize != output { layer.drawableSize = output }
        switch fx.present(handles, layer, active: { lease.active }) {
        case .presented: missedDrawables = 0
        case .noDrawable:
          guard lease.active else { return -5 }
          missedDrawables += 1
          if missedDrawables >= 3 {
            MapTrace.shared.event("fxDrawableTimeout")
            missedDrawables = 0
            deferFX()
          }
          return -3
        case .failed:
          MapTrace.shared.event("fxSubmitFailed")
          deferFX()
          return -3
        }
      }
      return code
    }
    var fxState: String {
      directPreview ? "直出" : fx != nil ? "MetalFX" : attempted.isEmpty ? "直出" : "FX 回退"
    }
    // The last owner always releases on this queue, including the layer.
    func dispose() { queue.async { [self] in reset() } }
    deinit { assert(ptr == nil) }
  }
  private final class MapHost: ObservableObject {
    let engine = Engine()
    @Published var displayed: Selection?
    @Published private(set) var failure: String?
    private var lease = MapLease()
    private var transientFailures = 0
    private var retryOnResume = false
    deinit {
      lease.revoke()
      clock?.invalidate()
      engine.dispose()
    }
    func close() {
      configure(choice, economy, false)
      displayed = nil
      presented = nil
      remaining = 0
      engine.dispose()
    }
    // An in-flight upload can be rejected as the OS backgrounds the app.
    // Recreate that scene at most once, without reusing any depth samples.
    private func recoverOrFail() {
      guard retryOnResume else { fail(); return }
      retryOnResume = false
      displayed = nil
      remaining = 0
      transientFailures = 0
      MapTrace.shared.event("resumeRebuild")
      invalidate()
    }
    private func fail() {
      stop()
      presented = nil
      remaining = 0
      if let request = pending {
        pending = nil
        locating = false
        request.completion(nil)
      }
      failure = "地图渲染已中断，已保存的标注仍在。"
      MapTrace.shared.event("mapFailed")
      engine.queue.async { [engine] in engine.reset() }
    }
    func retry() {
      retryOnResume = false
      failure = nil
      displayed = nil
      transientFailures = 0
      invalidate()
    }
    @Published var metrics = "正在采样…"
    @Published var fxState = ""
    init() {
      MapTrace.shared.observe { [weak self] text in self?.metrics = text }
    }
    @Published var camera = Camera() {
      didSet {
        guard camera != oldValue else { return }
        lastMotion = CACurrentMediaTime()
        wake()
      }
    }
    private struct Frame: Equatable {
      let camera: Camera
      let choice: Selection
      let economy: Bool
      let input, output: CGSize
      let preview: Bool
      let epoch: Int
    }
    private var presented: Frame?
    private var epoch = 0
    private var lastMotion = -Double.infinity
    private var remaining: UInt8 = 0
    private var clock: Timer?
    private var active = false
    private var choice = Selection(period: 0)
    private var economy = false
    private var time: Float = 0
    private var submittedAt: Double?
    private func wake() {
      guard active, failure == nil else { return }
      if let clock {
        if clock.fireDate.timeIntervalSinceNow > 1 / 60.0 { clock.fireDate = Date() }
        return
      }
      last = CACurrentMediaTime()
      MapTrace.shared.paused(false)
      let timer = Timer(timeInterval: 1 / 60.0, repeats: true) { [weak self] timer in
        guard let self else { timer.invalidate(); return }
        self.frame(self.choice, self.economy)
      }
      clock = timer
      RunLoop.main.add(timer, forMode: .common)
    }
    private func stop() {
      clock?.invalidate()
      clock = nil
      submittedAt = nil
      MapTrace.shared.paused(true)
    }
    func configure(_ selection: Selection, _ power: Bool, _ enabled: Bool) {
      choice = selection
      economy = power
      if enabled != active {
        lease.revoke()
        epoch += 1
        if enabled {
          retryOnResume = displayed != nil
          lease = MapLease()
          engine.queue.async { [engine] in engine.resumeFX() }
        }
      }
      active = enabled
      if active {
        wake()
      } else {
        keys.removeAll()
        stop()
        let request = pending
        pending = nil
        if request != nil { locating = false; request?.completion(nil) }
      }
    }
    func invalidate() { epoch += 1; wake() }
    struct Request {
      let samples: [Float]
      let eye: Camera
      let viewport: CGSize
      let completion: ([MapPoint]?) -> Void
    }
    private var pending: Request?
    @Published private(set) var locating = false
    func pick(_ points: [CGPoint], in size: CGSize, completion: @escaping ([MapPoint]?) -> Void) {
      guard active, failure == nil, !locating, size.width > 1, size.height > 1,
        points.allSatisfy({ CGRect(origin: .zero, size: size).contains($0) })
      else {
        completion(nil)
        return
      }
      let samples: [Float] = points.flatMap {
        [Float($0.x / size.width), Float($0.y / size.height), Float.zero]
      }
      pending = Request(
        samples: samples, eye: camera, viewport: size,
        completion: completion)
      locating = true
      wake()
    }
    private var busy = false

    var surface = CGSize.zero
    var screen = CGSize.zero
    var viewport = CGSize.zero
    var keys = Set<String>() { didSet { if !keys.isEmpty { wake() } } }
    var drawing = false
    private var last = CACurrentMediaTime()
    func frame(_ choice: Selection, _ economy: Bool) {
      let now = CACurrentMediaTime()
      MapTrace.shared.tick(now, busy: busy)
      let dt = min(0.05, now - last)
      last = now
      if !keys.isEmpty && !drawing {
        let v = max(18, camera.altitude * 0.75) * dt
        func axis(_ a: String, _ b: String) -> Double {
          (keys.contains(a) ? 1 : 0) - (keys.contains(b) ? 1 : 0)
        }
        camera.move(axis("d", "a") * v, axis("w", "s") * v)
      }
      guard !busy else { return }
      guard surface.width > 1, surface.height > 1 else { stop(); return }
      let lease = self.lease
      let eye = pending?.eye ?? camera
      let preview = pending == nil && !drawing && now - lastMotion < 0.16 && displayed == choice
      let frame = Frame(camera: eye, choice: choice, economy: economy, input: surface,
                        output: screen, preview: preview, epoch: epoch)
      if pending == nil && presented == frame {
        if preview || !keys.isEmpty { return }
        if remaining != 0 {
          let pump = remaining & 1 != 0
          // Advance the worker queue without redrawing all architecture for each pair of tiles.
          busy = true
          engine.queue.async { [weak self, engine] in
            let status = lease.active ? engine.pendingTerrain(eye, pump: pump) : 0
            if status == 255 { engine.reset() }
            else if status & 2 == 0, let ptr = engine.ptr {
              MapTrace.shared.completedSubmission(gpuMicros(ptr))
            }
            DispatchQueue.main.async { [weak self] in
              guard let self else { return }
              self.busy = false
              if status == 255 {
                self.displayed = nil
                if lease.active { self.recoverOrFail() }
                return
              }
              guard lease.active else { return }
              if status & 2 == 0 { self.retryOnResume = false }
              self.remaining = status
              if pump && status & 1 == 0 || status == 4 { self.presented = nil }
            }
          }
          return
        }
        // Keep the last full-quality frame, including the completed terrain.
        stop(); return
      }
      busy = true
      let input = surface
      let output = screen
      let aspect = Double(input.width / input.height)
      let stage =
        displayed == nil
        ? "open" : displayed != choice ? "period" : pending != nil ? "pick" : "draw"
      let request = pending
      pending = nil
      if let previous = submittedAt { time += Float(min(0.32, now - previous)) }
      submittedAt = now
      let t = time
      engine.queue.async { [engine, weak self] in
        var samples = request?.samples ?? []
        let mode = preview ? "交互预览 · RT 关" : economy ? "省电 · RT 关" : "均衡 · RT 开"
        let pixels = "\(Int(input.width))×\(Int(input.height))"
        func quality() -> String {
          let target = engine.fxState == "MetalFX"
            ? "→\(Int(output.width))×\(Int(output.height))" : ""
          return "\(mode) · \(engine.fxState) · \(periodsOfDay[choice.period])\n\(pixels)\(target)"
        }
        MapTrace.shared.start(stage, now, eye, quality())
        var result = autoreleasepool {
          engine.render(choice, economy, eye, t, preview, input, output, &samples, lease)
        }
        let terrain = result == 1 && lease.active ? engine.pendingTerrain(eye, pump: false) : 0
        if terrain == 255 { result = -4 }
        let ok = result
        let state = engine.fxState
        let gpuTime = ok == 1 ? engine.ptr.map { gpuMicros($0) } ?? 0 : 0
        MapTrace.shared.finish(ok, quality: quality(), gpuUs: gpuTime)
        if ok == -4 || ok == -5 { engine.reset() }
        let hits = ok == 1 ? request?.eye.unproject(samples, aspect: aspect) : nil
        DispatchQueue.main.async { [weak self] in
          guard let self else { return }
          self.busy = false
          if ok == -4 || ok == -5 { self.displayed = nil }
          guard lease.active else {
            if let request { self.locating = false; request.completion(nil) }
            return
          }
          if self.fxState != state { self.fxState = state }
          if ok == 1 {
            self.transientFailures = 0
            self.presented = frame
            self.remaining = terrain
            if terrain & 2 == 0 { self.retryOnResume = false }
            if terrain == 4 { self.presented = nil }
            if self.displayed != choice { self.displayed = choice }
          } else {
            self.presented = nil
            self.transientFailures += 1
            if ok == -4 || ok == -5 { self.recoverOrFail() }
            else if ok == -2 || self.transientFailures >= 8 { self.fail() }
          }
          if let request {
            self.locating = false
            request.completion(request.viewport == self.viewport && frame.epoch == self.epoch && self.choice == choice ? hits : nil)
          }
        }
      }
    }
    func drag(_ x: Double, _ y: Double, _ rotate: Bool) {
      if rotate {
        camera.yaw += x * 0.25
        camera.pitch -= y * 0.25
        camera.constrain()
      } else {
        camera.pan(x, y, height: Double(viewport.height))
      }
    }
    func layout(_ size: CGSize, _ scale: CGFloat) {
      let resized = viewport != size || screen != CGSize(width: round(size.width * scale), height: round(size.height * scale))
      viewport = size
      let factor = min(scale, 1536 / max(1, max(size.width, size.height)))
      surface = CGSize(
        width: 2 * floor(size.width * factor / 2), height: 2 * floor(size.height * factor / 2))
      screen = CGSize(width: round(size.width * scale), height: round(size.height * scale))
      if resized { invalidate() }
    }
  }
  #if os(macOS)
    private final class CanvasView: NSView {
      var host: MapHost!
      var rotate = false
      override var acceptsFirstResponder: Bool { true }
      override func layout() {
        super.layout()
        host?.layout(bounds.size, window?.backingScaleFactor ?? 2)
      }
      override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        window?.makeFirstResponder(self)
      }
      override func mouseDown(with event: NSEvent) { window?.makeFirstResponder(self) }
      override func mouseDragged(with event: NSEvent) {
        host.drag(event.deltaX, event.deltaY, rotate)
      }
      override func rightMouseDragged(with event: NSEvent) {
        host.drag(event.deltaX, event.deltaY, true)
      }
      override func scrollWheel(with event: NSEvent) {
        if event.hasPreciseScrollingDeltas {
          host.drag(event.scrollingDeltaX, -event.scrollingDeltaY, rotate)
        } else {
          host.camera.zoom(exp(-event.scrollingDeltaY * 0.09))
        }
      }
      override func magnify(with event: NSEvent) { host.camera.zoom(exp(-event.magnification)) }
      override func rotate(with event: NSEvent) {
        host.camera.yaw -= Double(event.rotation)
        host.camera.constrain()
      }
      override func keyDown(with e: NSEvent) {
        guard let k = e.charactersIgnoringModifiers?.lowercased(),
          ["w", "a", "s", "d"].contains(k)
        else {
          super.keyDown(with: e)
          return
        }
        host.keys.insert(k)
      }
      override func keyUp(with e: NSEvent) {
        host.keys.remove(e.charactersIgnoringModifiers?.lowercased() ?? "")
      }
      override func resignFirstResponder() -> Bool {
        host.keys.removeAll()
        return super.resignFirstResponder()
      }
    }
    private struct MapCanvas: NSViewRepresentable {
      let host: MapHost
      let rotate: Bool
      func makeNSView(context: Context) -> CanvasView {
        let v = CanvasView()
        v.host = host
        v.layer = host.engine.layer
        v.wantsLayer = true
        return v
      }
      func updateNSView(_ view: CanvasView, context: Context) { view.rotate = rotate }
    }
  #else
    private final class CanvasView: UIView, UIGestureRecognizerDelegate {
      var host: MapHost!
      var rotate = false
      private var pinching = false
      func setup(_ h: MapHost) {
        host = h
        layer.addSublayer(h.engine.layer)
        for g in [
          UIPanGestureRecognizer(target: self, action: #selector(pan)),
          UIPinchGestureRecognizer(target: self, action: #selector(pinch)),
          UIRotationGestureRecognizer(target: self, action: #selector(turn)),
        ] {
          g.delegate = self
          addGestureRecognizer(g)
        }
      }
      override func layoutSubviews() {
        super.layoutSubviews()
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        host.engine.layer.frame = bounds
        CATransaction.commit()
        host.layout(bounds.size, window?.screen.scale ?? 2)
      }
      func gestureRecognizer(
        _ g: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer
      ) -> Bool { true }
      @objc func pan(_ g: UIPanGestureRecognizer) {
        let d = g.translation(in: self)
        g.setTranslation(.zero, in: self)
        guard !pinching else { return }
        host.drag(d.x, d.y, g.numberOfTouches == 2 ? !rotate : rotate)
      }
      @objc func pinch(_ g: UIPinchGestureRecognizer) {
        pinching = g.state == .began || g.state == .changed
        host.camera.zoom(1 / max(0.01, g.scale))
        g.scale = 1
      }
      @objc func turn(_ g: UIRotationGestureRecognizer) {
        host.camera.yaw -= g.rotation / rad
        host.camera.constrain()
        g.rotation = 0
      }
    }
    private struct MapCanvas: UIViewRepresentable {
      let host: MapHost
      let rotate: Bool
      func makeUIView(context: Context) -> CanvasView {
        let v = CanvasView()
        v.setup(host)
        return v
      }
      func updateUIView(_ view: CanvasView, context: Context) { view.rotate = rotate }
    }
  #endif

  extension View {
    fileprivate func glassPlate(_ radius: CGFloat = 17) -> some View {
      self.foregroundStyle(.white)
        .background(
          ink.opacity(0.91), in: RoundedRectangle(cornerRadius: radius, style: .continuous)
        )
        .overlay(
          RoundedRectangle(cornerRadius: radius).strokeBorder(.white.opacity(0.18), lineWidth: 0.75)
        )
        .shadow(color: .black.opacity(0.14), radius: 7, y: 3)
    }
  }
  struct AtlasView: View {
    let home: () -> Void
    @StateObject private var host = MapHost()
    @StateObject private var notes = NoteStore()
    @State private var draft: MarkKind?
    @State private var editing: Int?
    @State private var confirmRemoval = false
    @State private var confirmClear = false
    @State private var showingExport = false
    @State private var diagnostics = false
    @State private var exportingTrace = false
    @State private var preparing = false
    @State private var exportFile: ExportNotes?
    private let times = periodsOfDay
    private let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "SkyArc"
    @AppStorage("atlas145.bookmark") private var bookmark = Data()
    #if targetEnvironment(simulator)
      @State private var period = CommandLine.arguments.contains("--atlas-dusk") ? 1 : 0
      @State private var economy = CommandLine.arguments.contains("--atlas-eco")
    #else
      @State private var period = 0
      @State private var economy = false
    #endif
    @State private var panel = false
    @State private var pins = true
    @State private var rotate = false
    @State private var tip = ""
    @State private var expiry = Date.distantPast
    @Environment(\.scenePhase) private var phase
    private struct Presentation: Equatable {
      let selection: Selection
      let economy, drawing: Bool
      let phase: ScenePhase
    }
    private var presentation: Presentation {
      Presentation(selection: choice, economy: economy, drawing: draft != nil, phase: phase)
    }
    private func updateRenderer(_ state: Presentation) {
      host.drawing = state.drawing
      host.configure(state.selection, state.economy, state.phase == .active)
    }
    private var choice: Selection { Selection(period: period) }
    private var waiting: Bool { host.displayed != choice }
    private func flash(_ text: String) {
      tip = text
      expiry = Date().addingTimeInterval(1.8)
      DispatchQueue.main.asyncAfter(deadline: .now() + 1.81) {
        if Date() >= expiry { tip = "" }
      }
    }
    private func begin(_ kind: MarkKind) {
      host.keys.removeAll()
      MapTrace.shared.event("mark", kind.rawValue)
      draft = kind
      panel = false
      editing = nil
      pins = true
      tip = ""
    }
    private func commit(_ points: [CGPoint], _ kind: MarkKind, size: CGSize) {
      guard !host.locating else { return }
      if kind == .line {
        guard let first = points.first,
          points.contains(where: { hypot($0.x - first.x, $0.y - first.y) >= 5 })
        else {
          flash("请拖动绘制一条线")
          return
        }
      }
      if kind == .area {
        let path = Path { p in
          p.addLines(points)
          p.closeSubpath()
        }
        guard points.count >= 3, path.boundingRect.width >= 8, path.boundingRect.height >= 8 else {
          flash("请画一个更大的范围")
          return
        }
      }
      let eye = host.camera
      let time = times[period]
      host.pick(points, in: size) { hits in
        guard let hits else {
          flash("请避开天空和地图边缘，再试一次")
          return
        }
        MapTrace.shared.event("save", kind.rawValue)
        editing = notes.insert(kind, hits, eye, time)
        draft = nil
        panel = false
      }
    }
    private func export() {
      do {
        exportingTrace = false
        exportFile = try ExportNotes(notes.book)
        showingExport = true
      } catch { flash("导出失败，请重试") }
    }
    private func revisit(_ note: MapNote) {
      host.camera = note.camera
      if let p = times.firstIndex(of: note.timeOfDay) { period = p }
      editing = note.id
      pins = true
      panel = false
    }
    private func locate(_ d: District) {
      host.camera.focus(d)
      panel = false
    }
    private func icon(
      _ symbol: String, _ label: String, _ active: Bool = false, action: @escaping () -> Void
    ) -> some View {
      Button(action: action) {
        Image(systemName: symbol).font(.system(size: 16, weight: .semibold))
          .foregroundStyle(active ? mint : .white).frame(width: 39, height: 40).contentShape(
            Rectangle())
      }.help(label).accessibilityLabel(label)
    }
    private func pill(_ text: String, _ active: Bool = false, action: @escaping () -> Void)
      -> some View
    {
      Button(action: action) {
        Text(text).font(.system(size: 13, weight: .semibold)).lineLimit(1)
          .foregroundStyle(active ? ink : .white)
          .frame(maxWidth: .infinity, minHeight: 32)
          .background(
            active ? mint : Color.white.opacity(0.08), in: RoundedRectangle(cornerRadius: 9))
      }
    }
    private func clear(_ kind: MarkKind?) {
      if notes.clear(kind) {
        if notes.find(editing) == nil { editing = nil }
        flash(kind.map { "已清空" + $0.title } ?? "已清空所有标注")
      }
    }
    private var menu: some View {
      VStack(alignment: .leading, spacing: 10) {
        HStack {
          Text("地图标注").font(.headline)
          Spacer()
          Text("\(notes.book.annotations.count) 条").font(.system(.subheadline, design: .monospaced))
            .foregroundStyle(mint)
          icon("xmark", "关闭") { panel = false }
        }
        HStack(spacing: 8) {
          ForEach([MarkKind.pin, .line, .area], id: \.self) { kind in
            Button {
              begin(kind)
            } label: {
              Label(kind.title, systemImage: kind.symbol)
                .font(.system(size: 15, weight: .semibold)).frame(
                  maxWidth: .infinity, minHeight: 43
                )
                .background(mint, in: RoundedRectangle(cornerRadius: 10)).foregroundStyle(ink)
            }
          }
        }.disabled(waiting)
        exportButton
        Button(role: .destructive) { confirmClear = true } label: {
          Label("清空标注", systemImage: "trash").frame(maxWidth: .infinity, minHeight: 38)
            .foregroundStyle(Color.red)
        }.disabled(notes.book.annotations.isEmpty || host.locating)
          .confirmationDialog("清空哪些标注？对应的想法和要求也会删除。", isPresented: $confirmClear,
                              titleVisibility: .visible) {
            ForEach([MarkKind.pin, .line, .area], id: \.self) { kind in
              let count = notes.book.annotations.filter { $0.kind == kind }.count
              if count > 0 {
                Button("清空" + kind.title + "（" + String(count) + "）", role: .destructive) {
                  clear(kind)
                }
              }
            }
            Button("全部清空（\(notes.book.annotations.count)）", role: .destructive) { clear(nil) }
            Button("取消", role: .cancel) {}
          }
        HStack {
          Button {
            diagnostics.toggle()
            if diagnostics { panel = false }
          } label: {
            Label("实时性能", systemImage: "waveform.path.ecg")
              .foregroundStyle(diagnostics ? mint : .white)
          }
          Spacer()
          Button(preparing ? "整理中…" : "导出诊断") {
            preparing = true
            MapTrace.shared.export { data in
              preparing = false
              guard let data else {
                flash("诊断导出失败")
                return
              }
              exportingTrace = true
              exportFile = ExportNotes(data: data)
              showingExport = true
            }
          }.disabled(preparing).foregroundStyle(mint)
        }.font(.system(size: 14, weight: .semibold)).frame(minHeight: 34)
        Text("本机持续记录，重启后可导出近期运行和系统诊断。").font(.caption)
          .foregroundStyle(.white.opacity(0.7)).fixedSize(horizontal: false, vertical: true)
        Divider().overlay(Color.white.opacity(0.24))
        if notes.book.annotations.isEmpty {
          Text("可落针、画线或沿边界画圈。标注自动保存在本机。").font(.system(size: 13)).foregroundStyle(
            .white.opacity(0.75)
          ).fixedSize(horizontal: false, vertical: true)
        } else {
          Text("我的标注").font(.system(size: 12, weight: .medium)).foregroundStyle(mint)
          ForEach(notes.book.annotations.reversed()) { n in
            Button {
              revisit(n)
            } label: {
              HStack {
                Text(n.number).monospacedDigit().foregroundStyle(mint)
                Image(systemName: n.kind.symbol)
                Text(n.label).lineLimit(1)
                Spacer()
                Image(systemName: "scope")
              }.font(.system(size: 14, weight: .medium)).frame(minHeight: 39).contentShape(
                Rectangle())
            }.help("回到标注机位并编辑")
          }
        }
        Divider().overlay(Color.white.opacity(0.24))
        Text("区域速览").font(.system(size: 12, weight: .medium)).foregroundStyle(mint)
        ForEach(districts) { d in
          Button {
            locate(d)
          } label: {
            HStack {
              Image(systemName: "location.north.line").foregroundStyle(mint)
              Text(d.title)
              Spacer()
              Image(systemName: "chevron.right").font(.caption2)
            }.font(.system(size: 14)).frame(minHeight: 36).contentShape(Rectangle())
          }
        }
      }.padding(.horizontal, 15).padding(.vertical, 10)
    }
    private var exportButton: some View {
      Button {
        export()
      } label: {
        Label("一起导出 · JSON", systemImage: "square.and.arrow.up")
          .font(.system(size: 14, weight: .semibold)).frame(maxWidth: .infinity, minHeight: 40)
          .background(.white.opacity(0.11), in: RoundedRectangle(cornerRadius: 10))
      }.disabled(notes.book.annotations.isEmpty).opacity(notes.book.annotations.isEmpty ? 0.45 : 1)
    }
    private func editor(_ n: MapNote, height: CGFloat) -> some View {
      ScrollView {
        VStack(alignment: .leading, spacing: 9) {
          HStack(spacing: 6) {
            Text(n.number).font(.system(size: 18, weight: .bold, design: .monospaced))
              .foregroundStyle(mint)
            Label(n.kind.label, systemImage: n.kind.symbol).font(.headline)
            Spacer()
            icon("scope", "回到原机位") { revisit(n) }
            icon("xmark", "关闭标注") { editing = nil }
          }
          Text(n.anchor.coordinates).font(.system(size: 11, weight: .medium, design: .monospaced))
            .foregroundStyle(.white.opacity(0.74)).minimumScaleFactor(0.76).lineLimit(1)
          Text("想法和修改要求").font(.system(size: 13, weight: .semibold))
          TextEditor(
            text: Binding(get: { notes.find(n.id)?.text ?? "" }, set: { notes.write(n.id, $0) })
          )
          .font(.system(size: 16)).scrollContentBackground(.hidden)
          .padding(7).frame(height: min(174, max(66, height - 222)))
          .background(Color.black.opacity(0.32), in: RoundedRectangle(cornerRadius: 9))
          .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(mint.opacity(0.42)))
          .accessibilityLabel("想法和修改要求")
          HStack(spacing: 7) {
            icon("trash", "删除标注") { confirmRemoval = true }
              .confirmationDialog(
                "删除标注 \(n.number)？", isPresented: $confirmRemoval, titleVisibility: .visible
              ) {
                Button("删除标注", role: .destructive) {
                  notes.remove(n.id)
                  editing = nil
                }
                Button("取消", role: .cancel) {}
              }
            Text(notes.error == nil ? "已自动保存" : "未保存").font(.caption).foregroundStyle(.secondary)
            Spacer()
            Button("完成") { editing = nil }.font(.system(size: 15, weight: .bold))
              .foregroundStyle(ink).frame(width: 70, height: 37).background(
                mint, in: RoundedRectangle(cornerRadius: 10))
          }
          exportButton
        }.padding(.horizontal, 14).padding(.vertical, 10)
      }.frame(width: 284, height: min(402, max(96, height))).glassPlate()
    }

    private var periods: some View {
      HStack(spacing: 3) {
        ForEach(0..<4, id: \.self) { i in
          pill(times[i], period == i) { period = i }
        }
      }.padding(5).frame(width: 214).glassPlate(14)
    }
    private var controls: some View {
      HStack(spacing: 0) {
        icon("hand.draw", "拖动平移", !rotate) { rotate = false }
        icon("rotate.3d", "拖动转向", rotate) { rotate = true }
        Divider().frame(height: 20)
        icon("minus.magnifyingglass", "缩小") { host.camera.zoom(1.35) }
        icon("plus.magnifyingglass", "放大") { host.camera.zoom(1 / 1.35) }
        Divider().frame(height: 20)
        icon("arrow.down.to.line", "垂直俯视") { host.camera.pitch = -89.9 }
        icon("location.north", "朝向正北") { host.camera.yaw = 0 }
        icon("bookmark", "记住机位") {
          bookmark = (try? JSONEncoder().encode(host.camera)) ?? Data()
          flash("已记住机位")
        }
        icon("bookmark.fill", "回到机位", !bookmark.isEmpty) {
          if let c = try? JSONDecoder().decode(Camera.self, from: bookmark) { host.camera = c }
        }.disabled(bookmark.isEmpty).opacity(bookmark.isEmpty ? 0.4 : 1)
      }.padding(3).glassPlate()
    }
    private var readout: some View {
      let c = host.camera
      let above = c.y - c.ground
      return Text(
        String(
          format: "距地 %.0f m   方位 %03.0f°   俯仰 %+.0f°   %.2f×", above, c.yaw, c.pitch,
          c.magnification)
      )
      .font(.system(size: 12, weight: .medium, design: .monospaced)).padding(.horizontal, 12)
      .padding(.vertical, 8).glassPlate()
    }
    private func markers(_ size: CGSize) -> some View {
      ZStack(alignment: .topLeading) {
        Canvas { context, _ in
          for n in notes.book.annotations where n.kind != .pin {
            let p = n.points.compactMap { host.camera.project($0, size) }
            guard p.count == n.points.count, p.count >= n.kind.minimum else { continue }
            let path = Path { path in
              path.addLines(p)
              if n.kind == .area { path.closeSubpath() }
            }
            let color = editing == n.id ? mint : Color(red: 1, green: 0.77, blue: 0.25)
            if n.kind == .area { context.fill(path, with: .color(color.opacity(0.19))) }
            context.stroke(path, with: .color(ink.opacity(0.8)), lineWidth: 4)
            context.stroke(path, with: .color(color), lineWidth: 2.4)
          }
        }.allowsHitTesting(false)
        ForEach(notes.book.annotations) { n in
          if let p = host.camera.project(n.anchor, size),
            CGRect(origin: .zero, size: size).contains(p)
          {
            let color =
              editing == n.id
              ? mint : (n.kind == .pin ? Color.white : Color(red: 1, green: 0.77, blue: 0.25))
            Button {
              panel = false
              editing = n.id
            } label: {
              VStack(spacing: 0) {
                Text(n.number).font(.system(size: 13, weight: .bold, design: .monospaced))
                  .padding(.horizontal, 6).frame(minWidth: 32, minHeight: 32)
                  .background(color, in: Capsule()).foregroundStyle(ink)
                  .overlay(Capsule().stroke(ink, lineWidth: 1.5))
                Rectangle().fill(color).frame(width: 2, height: 11)
                Circle().fill(color).frame(width: 6, height: 6)
              }.frame(minWidth: 44).contentShape(Rectangle()).shadow(
                color: .black.opacity(0.8), radius: 3, y: 2)
            }.position(x: p.x, y: p.y - 21.5).help(n.label).accessibilityLabel(
              n.number + " " + n.label)
          }
        }
      }.frame(width: size.width, height: size.height).clipped()
    }
    private func bar(width: CGFloat) -> some View {
      HStack {
        Button {
          editing = nil
          panel.toggle()
        } label: {
          HStack(spacing: 8) {
            Image(systemName: "mappin.and.ellipse").foregroundStyle(mint)
            if width > 530 { Text("地图标注").font(.system(size: 15, weight: .bold)) }
            Text("\(notes.book.annotations.count)").font(
              .system(size: 13, weight: .semibold, design: .monospaced)
            ).foregroundStyle(mint)
          }.padding(.horizontal, 14).frame(height: 43).glassPlate(14)
        }.accessibilityLabel("地图标注")
        Spacer(minLength: 3)
        if width > 452 { periods }
        Spacer(minLength: 3)
        HStack(spacing: 0) {
          icon(pins ? "eye" : "eye.slash", "显示或隐藏标注", pins) {
            pins.toggle()
            if !pins { editing = nil }
          }
          icon("house", "返回主界面") { home() }
          icon("map", "回到全景") {
            host.camera = Camera()
            editing = nil
          }
          icon(economy ? "leaf.fill" : "leaf", "省电模式", economy) {
            economy.toggle()
            flash(economy ? "省电 · 简易阴影 · 静止时尝试超分" : "均衡 · 开启 RT")
          }
        }.glassPlate(14)
      }
    }
    private func layer(_ size: CGSize) -> some View {
      ZStack {
        MapCanvas(host: host, rotate: rotate).allowsHitTesting(draft == nil)
        if pins && host.displayed != nil { markers(size) }
        if let tool = draft {
          MarkSurface(kind: tool) { points in commit(points, tool, size: size) }
            .allowsHitTesting(!host.locating)
        }
      }.frame(width: size.width, height: size.height)
    }
    private func chrome(_ size: CGSize) -> some View {
      let compact = size.height < 610
      let side = max(90, size.height - (compact ? 75 : 96))
      return VStack(spacing: 8) {
        if let tool = draft {
          HStack(spacing: 12) {
            Image(systemName: tool.symbol).foregroundStyle(mint)
            Text(
              host.locating
                ? "正在定位…"
                : tool == .pin ? "点按地图落针，或拖到目标后松开" : tool == .line ? "拖动画线，松开结束" : "沿区域边缘画圈，松开自动闭合"
            )
            .font(.system(size: 14, weight: .semibold)).lineLimit(2)
            Button("取消") {
              draft = nil
              tip = ""
            }.foregroundStyle(mint).disabled(host.locating)
          }.padding(.horizontal, 14).frame(height: 44).glassPlate(14)
        } else {
          bar(width: size.width)
        }
        HStack(alignment: .top, spacing: 6) {
          if panel {
            ScrollView { menu }.frame(width: 268, height: min(572, side)).glassPlate()
          }
          VStack(alignment: .trailing, spacing: 7) {
            if host.displayed != nil && draft == nil && (!compact || (!panel && editing == nil))
              && size.width > 650 && (!compact || !diagnostics)
            {
              readout
            }
            if diagnostics && draft == nil && (!compact || (!panel && editing == nil)) {
              Text(host.metrics).font(.system(size: 11, design: .monospaced))
                .padding(9).glassPlate(11).allowsHitTesting(false)
            } else if host.fxState == "FX 回退" && draft == nil {
              Text("此设备未启用 MetalFX").font(.caption).padding(7).glassPlate()
            }
            if waiting || !tip.isEmpty || notes.error != nil {
              HStack {
                if waiting { ProgressView().controlSize(.small).tint(mint) }
                Text(notes.error ?? (waiting ? (host.displayed == nil ? "正在加载地图" : "正在切换时段") : tip))
                  .font(.system(size: 13, weight: .semibold))
              }.padding(11).glassPlate()
            }
            Spacer()
            if draft == nil && editing == nil && !panel {
              VStack(spacing: 1) {
                icon("arrow.up", "升高视角") { host.camera.elevate(1.25) }
                Divider().frame(width: 24)
                icon("arrow.down", "降低视角") { host.camera.elevate(0.8) }
              }.padding(3).glassPlate()
              Spacer()
              if !compact {
                #if os(macOS)
                  Text("WASD 移动   右拖转向   捏合或滚轮缩放   侧键升降").font(.caption).padding(9).glassPlate()
                #else
                  Text("单指拖动 · 双指转向 · 捏合缩放 · 侧键升降").font(.caption).padding(9).glassPlate()
                #endif
              }
              controls
            }
          }.frame(maxWidth: .infinity, alignment: .trailing)
          if let n = notes.find(editing) { editor(n, height: side) }
        }
      }.padding(compact ? 10 : 18)
    }
    var body: some View {
      ZStack {
        ink.ignoresSafeArea()
        GeometryReader { full in layer(full.size) }.ignoresSafeArea(.all)
        GeometryReader { geo in chrome(geo.size) }
        if let reason = host.failure {
          Color.black.opacity(0.56).ignoresSafeArea()
          VStack(spacing: 14) {
            Text(reason)
            HStack(spacing: 24) {
              Button("返回主界面", action: home)
              Button("重试") { host.retry() }.foregroundStyle(mint)
            }
          }.padding(20).glassPlate()
        }
      }.buttonStyle(.plain).preferredColorScheme(.dark)
        .fileExporter(
          isPresented: $showingExport, document: exportFile, contentType: .json,
          defaultFilename: (exportingTrace ? "SkyArc-运行诊断-" : "SkyArc-地图标注-") + build
        ) {
          result in
          switch result {
          case .success: flash(exportingTrace ? "已导出运行诊断" : "已导出全部标注")
          case .failure(let error): flash("导出失败 · " + error.localizedDescription)
          }
        }

        .onDisappear { host.close() }
        #if os(iOS)
          .onChange(of: presentation, initial: true) { old, state in
            if state.phase != old.phase {
              MapTrace.shared.lifecycle(String(describing: state.phase), state.phase == .active)
            }
            updateRenderer(state)
          }
        #else
          .onAppear { updateRenderer(presentation) }
          .onChange(of: phase) { state in
            MapTrace.shared.lifecycle(String(describing: state), state == .active)
          }
          .onChange(of: presentation, perform: updateRenderer)
        #endif
    }
  }

  #if os(macOS)
  private struct MacHome: View {
    @State private var editing = CommandLine.arguments.contains("--studio-editor")
    @State private var selection = FlightChoice(drone: CommandLine.arguments.contains("--drone"))
    @State private var flight: Process?
    @State private var failed = false

    private func fly(_ choice: FlightChoice) {
      if flight != nil { return }
      let task = Process()
      task.executableURL = Bundle.main.url(forAuxiliaryExecutable: "sky-arc")
      task.arguments = ["--preset", String(choice.route),
                        ["--day", "--dusk", "--night", "--sunset"][choice.time], "--follow"]
                        + (choice.drone ? ["--drone"] : [])
      let window = NSApp.keyWindow
      task.terminationHandler = { _ in
        DispatchQueue.main.async {
          flight = nil
          window?.makeKeyAndOrderFront(nil)
          NSApp.activate(ignoringOtherApps: true)
        }
      }
      do {
        try task.run()
        flight = task
        window?.orderOut(nil)
      } catch { failed = true }
    }

    var body: some View {
      if editing { AtlasView { editing = false } }
      else {
        Departure(start: fly, openEditor: { editing = true }, choice: $selection)
          .alert("无法启动飞行模式", isPresented: $failed) { Button("好") {} }
      }
    }
  }
  #endif

  @main struct AtlasApp: App {
    var body: some Scene {
      WindowGroup("SkyArc") {
        #if os(macOS)
        MacHome()
            .frame(minWidth: 810, minHeight: 550)
        #else
        SkyArc().statusBarHidden().persistentSystemOverlays(.hidden)
          #endif
      }
      #if os(macOS)
        .defaultSize(width: 1320, height: 850)
        .commands { CommandGroup(replacing: .newItem) {} }
      #endif
    }
  }
#endif
