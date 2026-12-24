#if os(iOS) || os(macOS)
  import Foundation
  import QuartzCore
  import MetricKit
  #if os(iOS)
    import UIKit
  #endif

  // All counters and disk operations live off both the UI and render queues.
  // Timing ends at host submission, not GPU completion. A separate clock keeps
  // sampling if either queue stops making progress.
  final class MapTrace: NSObject, MXMetricManagerSubscriber, @unchecked Sendable {
    static let shared = MapTrace()
    private let io = DispatchQueue(label: "skyarc.map.trace", qos: .utility)
    private let folder: URL
    private let session = UUID().uuidString
    var panicPath: String { folder.appendingPathComponent(session + ".panic").path }
    private let begin = CACurrentMediaTime()
    private var timer: DispatchSourceTimer?
    private var stream: FileHandle?
    private var bytes = 0
    private var failed = false
    private var active = true
    private var resting = false
    private var previous = CACurrentMediaTime()
    private var heartbeat = CACurrentMediaTime()
    private var submitted: Double?
    private var job: Double?
    private var stage = "idle"
    private var camera = Camera()
    private var view: String {
      String(
        format: "%.1f %.1f %.1f %.2f %.2f %.3f", camera.x, camera.y, camera.z, camera.yaw,
        camera.pitch, camera.magnification)
    }
    private var gpuPeak: UInt32 = 0
    private var gpuSamples = 0
    private var mode = ""
    private var frames = 0, skipped = 0, errors = 0, cancellations = 0
    private var peakDraw = 0.0, peakGap = 0.0, peakMain = 0.0, peakQueue = 0.0
    private var lastError = 0.0
    private var status: ((String) -> Void)?

    init(
      folder: URL = URL.applicationSupportDirectory.appendingPathComponent(
        "org.skyarc.flightlab/Trace", isDirectory: true)
    ) {
      self.folder = folder
      super.init()
      io.async { [self] in
        self.open()
        self.collectPanics()
        self.record(
          "launch",
          [
            "build": Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "?",
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
          ])
        let clock = DispatchSource.makeTimerSource(queue: self.io)
        clock.schedule(deadline: .now() + 1, repeating: 1, leeway: .milliseconds(60))
        clock.setEventHandler { [weak self] in self?.sample() }
        self.timer = clock
        clock.resume()
      }
      MXMetricManager.shared.add(self)
      #if os(iOS)
        NotificationCenter.default.addObserver(
          self, selector: #selector(warning),
          name: UIApplication.didReceiveMemoryWarningNotification, object: nil)
      #endif
    }
    @objc private func warning() { event("memoryWarning") }
    func observe(_ update: @escaping (String) -> Void) { io.async { self.status = update } }
    func event(_ name: String, _ detail: String = "") {
      io.async { self.record(name, ["detail": detail]) }
    }
    func lifecycle(_ state: String, _ running: Bool) {
      io.async {
        self.active = running
        self.previous = CACurrentMediaTime()
        self.heartbeat = self.previous
        self.submitted = nil
        self.reset()
        self.record("phase", ["state": state])
        if !running { try? self.stream?.synchronize() }
      }
    }
    func paused(_ value: Bool) {
      io.async {
        guard self.resting != value else { return }
        self.resting = value
        self.submitted = nil
        self.heartbeat = CACurrentMediaTime()
        self.record(value ? "renderPaused" : "renderResumed", [:])
      }
    }
    func tick(_ now: Double, busy: Bool) {
      io.async {
        self.peakMain = max(self.peakMain, now - self.heartbeat)
        self.heartbeat = now
        if busy { self.skipped += 1 }
      }
    }
    func start(_ name: String, _ scheduled: Double, _ eye: Camera, _ quality: String) {
      let t = CACurrentMediaTime()
      io.async {
        self.job = t
        self.stage = name
        self.peakQueue = max(self.peakQueue, t - scheduled)
        self.camera = eye
        if name != "draw" || self.mode != quality {
          self.mode = quality
          self.record("begin", ["stage": name, "camera": self.view, "mode": quality])
        }
      }
    }
    // A final map frame may finish after finish() but before going idle.
    // Consume its timing once without attributing another draw to the host.
    func completedSubmission(_ gpuUs: UInt32) {
      guard gpuUs > 0 else { return }
      io.async {
        self.gpuPeak = max(self.gpuPeak, gpuUs)
        self.gpuSamples += 1
      }
    }
    func finish(_ code: Int32, quality: String, gpuUs: UInt32 = 0) {
      let t = CACurrentMediaTime()
      io.async {
        self.mode = quality
        let elapsed = t - (self.job ?? t)
        if gpuUs > 0 {
          self.gpuPeak = max(self.gpuPeak, gpuUs)
          self.gpuSamples += 1
        }
        self.peakDraw = max(self.peakDraw, elapsed)
        if code == 1 {
          if let last = self.submitted { self.peakGap = max(self.peakGap, t - last) }
          self.submitted = t
          self.frames += 1
        } else if code == -5 {
          self.cancellations += 1
        } else {
          self.errors += 1
        }
        if self.stage != "draw" || (code != 1 && t - self.lastError >= 1) || elapsed > 0.5 {
          self.record("end", ["stage": self.stage, "code": code, "ms": Int(elapsed * 1000)])
          if code != 1 { self.lastError = t }
        }
        self.job = nil
        self.stage = "idle"
      }
    }
    private func reset() {
      frames = 0
      skipped = 0
      errors = 0
      cancellations = 0
      gpuPeak = 0
      gpuSamples = 0
      peakDraw = 0
      peakGap = 0
      peakMain = 0
      peakQueue = 0
    }
    private func sample() {
      guard active else { return }
      let now = CACurrentMediaTime()
      let fps = Int((Double(frames) / max(now - previous, 0.01)).rounded())
      let ui = Int(max(peakMain, resting ? 0 : now - heartbeat) * 1000)
      let draw = Int(max(peakDraw, now - (job ?? now)) * 1000)
      let gap = Int(max(peakGap, resting ? 0 : now - (submitted ?? previous)) * 1000)
      let memory = footprint()
      record(
        "sample",
        [
          "fps": fps, "renderPaused": resting, "maxSubmitGapMs": gap, "maxRenderMs": draw,
          "maxMainGapMs": ui, "maxQueueMs": Int(peakQueue * 1000), "busyTicks": skipped,
          "gpuSceneSamples": gpuSamples, "gpuSceneMaxUs": gpuPeak,
          "errors": errors, "cancellations": cancellations, "stage": stage, "camera": view, "mode": mode,
          "footprintMiB": memory, "thermal": ProcessInfo.processInfo.thermalState.rawValue,
        ])
      let gpu = gpuSamples > 0 ? String(format: "%.1f ms", Double(gpuPeak) / 1000) : "—"
      let detail = resting ? "静止 · 已暂停渲染   \(memory) MiB\n\(mode)" :
        "\(fps) FPS   最长帧隔 \(gap) ms   \(memory) MiB\n提交 \(draw) ms   主线程 \(ui) ms   GPU \(gpu)\n\(mode)"
      let message = failed ? "日志写入失败，请检查存储空间" : detail
      if let status { DispatchQueue.main.async { status(message) } }
      previous = now
      reset()
    }
    private func footprint() -> Int {
      var info = task_vm_info_data_t()
      var count = mach_msg_type_number_t(
        MemoryLayout.size(ofValue: info) / MemoryLayout<integer_t>.size)
      let result = withUnsafeMutablePointer(to: &info) {
        $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
          task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &count)
        }
      }
      return result == KERN_SUCCESS ? Int(info.phys_footprint >> 20) : -1
    }
    private func files(_ ext: String) throws -> [URL] {
      try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
        .filter { $0.pathExtension == ext }.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }
    // Recover the independent last-location file after a Rust abort. Keep
    // its original session ID even if the final JSONL write was torn.
    private func collectPanics() {
      guard let paths = try? files("panic") else { return }
      for file in paths where file.path != panicPath {
        if let detail = try? String(contentsOf: file, encoding: .utf8) {
          record(
            "previousRustPanic",
            ["sourceSession": file.deletingPathExtension().lastPathComponent, "location": detail])
          if !failed { try? FileManager.default.removeItem(at: file) }
        }
      }
    }
    private func open() {
      do {
        var root = folder
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? root.setResourceValues(values)
        try stream?.close()
        let path = root.appendingPathComponent(
          "\(Int(Date().timeIntervalSince1970 * 1000))-\(session).jsonl")
        try Data().write(to: path)
        stream = try FileHandle(forWritingTo: path)
        bytes = 0
        for old in try files("jsonl").dropLast(6) { try FileManager.default.removeItem(at: old) }
      } catch { failed = true }
    }
    private func record(_ name: String, _ data: [String: Any]) {
      if bytes >= 512 * 1024 { open() }
      do {
        var row = data
        row["event"] = name
        row["session"] = session
        row["unixTime"] = Date().timeIntervalSince1970
        row["elapsedMs"] = Int((CACurrentMediaTime() - begin) * 1000)
        var line = try JSONSerialization.data(withJSONObject: row)
        line.append(10)
        try stream?.write(contentsOf: line)
        bytes += line.count
      } catch { failed = true }
    }
    func didReceive(_ payloads: [MXDiagnosticPayload]) {
      for payload in payloads {
        let raw = payload.jsonRepresentation()
        io.async {
          do {
            let url = self.folder.appendingPathComponent(
              "\(Date().timeIntervalSince1970)-\(UUID()).json")
            try raw.write(to: url, options: .atomic)
            for old in try self.files("json").dropLast(4) {
              try FileManager.default.removeItem(at: old)
            }
            self.record("metricKit", ["bytes": raw.count])
          } catch { self.failed = true }
        }
      }
    }
    func export(_ done: @escaping (Data?) -> Void) {
      io.async {
        let data: Data?
        do {
          var records = [Any]()
          for url in try self.files("jsonl") {
            // A process may have been killed in the middle of the last line.
            for line in try Data(contentsOf: url).split(separator: UInt8(10)) {
              if let row = try? JSONSerialization.jsonObject(with: Data(line)) {
                records.append(row)
              }
            }
          }
          let reports = try self.files("json").map {
            try JSONSerialization.jsonObject(with: Data(contentsOf: $0))
          }
          data = try JSONSerialization.data(withJSONObject: [
            "format": "SkyArc.MapTrace/1", "events": records, "metricKit": reports,
            "cameraFields": "x y z yaw pitch magnification", "writeFailed": self.failed,
            "timings":
              "FPS counts host submissions. Map GPU scene timing is requested per submission since Build 158, every eighth in older builds. Reports completed samples only, excluding MetalFX. Zero samples means unavailable. Camera angles in degrees.",
          ])
        } catch { data = nil }
        DispatchQueue.main.async { done(data) }
      }
    }
  }
#endif
