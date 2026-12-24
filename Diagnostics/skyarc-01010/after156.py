from pathlib import Path
d=Path('platform/Apple/FlightLab')
f=d/'FlightFX.swift'
s=f.read_text().replace('Balanced mode only.','Apple scene upscaling.').replace('_ layer: CAMetalLayer) -> Outcome {','_ layer: CAMetalLayer, active: () -> Bool = { true }) -> Outcome {').replace('guard let drawable = layer.nextDrawable() else','guard active(), let drawable = layer.nextDrawable(), active() else').replace('      cmd.present(drawable)','      guard active() else { return .noDrawable }\n      cmd.present(drawable)')
f.write_text(s)
f=d/'Atlas.swift'
s=f.read_text().replace('retryCount = min(5, retryCount + 1)','retryCount += 1\n      guard retryCount <= 5 else { retryAfter = .infinity; return }').replace('''        if !fx.submit(handles, layer) {
          MapTrace.shared.event("fxSubmitFailed")
          deferFX()
          return -3
        }
        retryCount = 0''','''        switch fx.present(handles, layer, active: { lease.active }) {
        case .presented: break
        case .noDrawable: return lease.active ? -3 : -5
        case .failed:
          MapTrace.shared.event("fxSubmitFailed")
          deferFX()
          return -3
        }''')
s=s.replace('''      failure = "地图渲染已中断''','''      if let request = pending {
        pending = nil
        locating = false
        request.completion(nil)
      }
      failure = "地图渲染已中断''')
s=s.replace('    private var lastRefresh = 0.0\n','').replace('if remaining && now - lastRefresh < 0.32 {','if remaining {').replace('            self.lastRefresh = now\n','').replace('        if !remaining { stop(); return }','        stop(); return')
s=s.replace('    @State private var period = 0','''    #if targetEnvironment(simulator)
      @State private var period = CommandLine.arguments.contains("--atlas-dusk") ? 1 : 0
      @State private var economy = CommandLine.arguments.contains("--atlas-eco")
    #else
      @State private var period = 0
      @State private var economy = false
    #endif''').replace('    @State private var rotate = false\n    @State private var economy = false','    @State private var rotate = false')
f.write_text(s)
