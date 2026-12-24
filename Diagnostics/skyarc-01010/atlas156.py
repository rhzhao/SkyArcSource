from pathlib import Path
f=Path('platform/Apple/FlightLab/Atlas.swift')
s=f.read_text()
def change(a,b):
 global s
 assert a in s, a
 s=s.replace(a,b,1)
change('  ) -> OpaquePointer\n','  ) -> OpaquePointer?\n')
change('    _ fx: UnsafeMutablePointer<ArcFXFrame>?\n','''    _ fx: UnsafeMutablePointer<ArcFXFrame>?,
    _ isActive: @convention(c) (UnsafeMutableRawPointer?) -> Bool,
    _ context: UnsafeMutableRawPointer?
''')
change('  private final class Engine {','''  // A new lease for each foreground visit. Rust borrows it only during renderMap.
  // A job that began before backgrounding cannot become valid again on resume.
  private final class MapLease {
    private let lock = NSLock()
    private var valid = true
    var active: Bool { lock.lock(); defer { lock.unlock() }; return valid }
    func revoke() { lock.lock(); valid = false; lock.unlock() }
  }

  private final class Engine {''')
change('    init() { layer.device = MTLCreateSystemDefaultDevice() }','''    private var retryAfter = 0.0
    private var retryCount = 0
    init() { layer.device = MTLCreateSystemDefaultDevice() }

    // Serial render queue only. A failed world is never used for picking or drawing again.
    func reset() {
      fx = nil
      attempted = []
      retryAfter = 0
      retryCount = 0
      if let ptr { closeMap(ptr); self.ptr = nil }
    }
    private func deferFX() {
      fx = nil
      retryCount = min(5, retryCount + 1)
      retryAfter = CACurrentMediaTime() + 0.15 * Double(1 << (retryCount - 1))
    }
    func resumeFX() {
      if retryAfter > 0 || fx?.failed == true {
        attempted = []
        fx = nil
        retryAfter = 0
        retryCount = 0
      }
    }''')
change('func pendingTerrain(_ eye: Camera, pump: Bool) -> Bool {\n      guard let ptr else { return false }\n      return mapPending(ptr, pump ? 1 : 0, Float(eye.x), Float(eye.y), Float(eye.z)) != 0','''func pendingTerrain(_ eye: Camera, pump: Bool) -> UInt8 {
      guard let ptr else { return 255 }
      return mapPending(ptr, pump ? 1 : 0, Float(eye.x), Float(eye.y), Float(eye.z))''')
change('      _ input: CGSize, _ output: CGSize, _ samples: inout [Float]\n    ) -> Int32 {','''      _ input: CGSize, _ output: CGSize, _ samples: inout [Float], _ lease: MapLease
    ) -> Int32 {
      guard lease.active else { return -5 }''')
change('      if attempted != plan {\n        attempted = plan','''      if fx?.failed == true { deferFX() }
      if attempted != plan || (retryAfter > 0 && CACurrentMediaTime() >= retryAfter) {
        if attempted != plan { retryCount = 0 }
        retryAfter = 0
        attempted = plan''')
change('      if fx?.failed == true { fx = nil }\n','')
change('          renderMap(\n','''          withExtendedLifetime(lease) {
            renderMap(
''')
change('            buffer.baseAddress, UInt32(buffer.count / 3), fx == nil ? nil : result)\n','''            buffer.baseAddress, UInt32(buffer.count / 3), fx == nil ? nil : result,
            { raw in
              guard let raw else { return false }
              return Unmanaged<MapLease>.fromOpaque(raw).takeUnretainedValue().active
            }, Unmanaged.passUnretained(lease).toOpaque())
          }
''')
change('      if let fx, code == 1 {','''      guard lease.active else { return -5 }
      if let fx, code == 1 {''')
change('          self.fx = nil\n          return -3\n        }','''          deferFX()
          return -3
        }
        retryCount = 0''')
change('    @Published var displayed: Selection?','''    @Published var displayed: Selection?
    @Published private(set) var failure: String?
    private var lease = MapLease()
    private var transientFailures = 0
    deinit { lease.revoke(); clock?.invalidate() }
    private func fail() {
      stop()
      presented = nil
      remaining = false
      failure = "地图渲染已中断，已保存的标注仍在。"
      MapTrace.shared.event("mapFailed")
      engine.queue.async { [engine] in engine.reset() }
    }
    func retry() {
      failure = nil
      displayed = nil
      transientFailures = 0
      invalidate()
    }''')
change('    private var animate = false\n','')
change('      guard active else { return }','      guard active, failure == nil else { return }')
change('    func configure(_ selection: Selection, _ power: Bool, _ water: Bool, _ enabled: Bool) {','    func configure(_ selection: Selection, _ power: Bool, _ enabled: Bool) {')
change('''      animate = water
      if enabled && !active { epoch += 1 }
      active = enabled
      if active { wake() } else { keys.removeAll(); stop() }''','''      if enabled != active {
        lease.revoke()
        epoch += 1
        if enabled {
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
      }''')
change('guard !locating, size.width','guard active, failure == nil, !locating, size.width')
change('      let eye = pending?.eye ?? camera','      let lease = self.lease\n      let eye = pending?.eye ?? camera')
change('''            let more = engine.pendingTerrain(eye, pump: true)
            DispatchQueue.main.async { [weak self] in
              self?.busy = false
              self?.remaining = more
              if !more { self?.presented = nil }
            }''','''            let status = lease.active ? engine.pendingTerrain(eye, pump: true) : 0
            if status == 255 { engine.reset() }
            DispatchQueue.main.async { [weak self] in
              guard let self else { return }
              self.busy = false
              guard lease.active else { return }
              if status == 255 { self.fail(); return }
              self.remaining = status != 0
              if status == 0 { self.presented = nil }
            }''')
change('''        if !remaining {
          if !animate { stop(); return }
          if now - lastRefresh < 0.25 {
            clock?.fireDate = Date(timeIntervalSinceNow: 0.25 - (now - lastRefresh))
            return
          }
        }''','''        // Keep the last full-quality frame, including the completed terrain.
        if !remaining { stop(); return }''')
change('''        let ok = autoreleasepool {
          engine.render(choice, economy, eye, t, preview, input, output, &samples)
        }
        let more = ok == 1 && engine.pendingTerrain(eye, pump: false)
        let state = engine.fxState
        MapTrace.shared.finish(ok, quality: quality(), gpuUs: engine.ptr.map { gpuMicros($0) } ?? 0)''','''        var result = autoreleasepool {
          engine.render(choice, economy, eye, t, preview, input, output, &samples, lease)
        }
        let terrain = result == 1 && lease.active ? engine.pendingTerrain(eye, pump: false) : 0
        if terrain == 255 { result = -4 }
        let ok = result
        let state = engine.fxState
        let gpuTime = ok == 1 ? engine.ptr.map { gpuMicros($0) } ?? 0 : 0
        MapTrace.shared.finish(ok, quality: quality(), gpuUs: gpuTime)
        if ok == -4 || ok == -5 { engine.reset() }''')
change('''          if self.fxState != state { self.fxState = state }
          if ok == 1 {''','''          self.busy = false
          guard lease.active else {
            if let request { self.locating = false; request.completion(nil) }
            return
          }
          if self.fxState != state { self.fxState = state }
          if ok == 1 {
            self.transientFailures = 0''')
change('            self.remaining = more','            self.remaining = terrain != 0')
change('''            self.presented = nil
          }
          self.busy = false
          if let request {''','''            self.presented = nil
            self.transientFailures += 1
            if ok == -4 || ok == -2 || self.transientFailures >= 8 { self.fail() }
          }
          if let request {''')
change('    @AppStorage("atlas.animateIdle") private var animate = false\n','')
change('let economy, animate, drawing: Bool','let economy, drawing: Bool')
change('economy: economy, animate: animate, drawing:','economy: economy, drawing:')
change('host.configure(state.selection, state.economy, state.animate, state.phase == .active)','host.configure(state.selection, state.economy, state.phase == .active)')
change('''        Toggle("静止时保留水波 · 4 帧/秒", isOn: $animate).tint(mint)
          .font(.system(size: 14, weight: .medium))
''','')
change('host.configure(choice, economy, animate, false)','host.configure(choice, economy, false)')
change('''        GeometryReader { geo in chrome(geo.size) }''','''        GeometryReader { geo in chrome(geo.size) }
        if let reason = host.failure {
          Color.black.opacity(0.56).ignoresSafeArea()
          VStack(spacing: 14) {
            Text(reason)
            HStack(spacing: 24) {
              Button("返回主界面", action: home)
              Button("重试") { host.retry() }.foregroundStyle(mint)
            }
          }.padding(20).glassPlate()
        }''')
change('    private let times = periodsOfDay','''    private let times = periodsOfDay
    private let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "SkyArc"''')
change('exportingTrace ? "SkyArc-运行诊断-155" : "SkyArc-地图标注-155"','(exportingTrace ? "SkyArc-运行诊断-" : "SkyArc-地图标注-") + build')
f.write_text(s)
