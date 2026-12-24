from pathlib import Path
p=Path('platform/Apple/FlightLab/Atlas.swift')
s=p.read_text()
def change(a,b):
 global s
 assert a in s,a
 s=s.replace(a,b,1)
change('    private var retryAfter = 0.0','    private var directPreview = false\n    private var retryAfter = 0.0')
change('      attempted = []\n      retryAfter', '      attempted = []\n      directPreview = false\n      retryAfter')
change('''      let plan =
        !(preview && economy) && output.width > input.width && output.height > input.height''','''      // Retain the scaler across drags. Only the output path changes in
      // economy preview, so a gesture cannot bypass the failure backoff.
      directPreview = preview && economy
      let plan =
        output.width > input.width && output.height > input.height''')
change('      if attempted != plan || (retryAfter > 0 && CACurrentMediaTime() >= retryAfter) {','      if !directPreview && (attempted != plan || (retryAfter > 0 && CACurrentMediaTime() >= retryAfter)) {')
change('      var handles = ArcFXFrame()', '''      let presenter = directPreview ? nil : fx
      var handles = ArcFXFrame()''')
change('fx == nil ? nil : result,','presenter == nil ? nil : result,')
change('      if let fx, code == 1 {','      if let fx = presenter, code == 1 {')
change('    var fxState: String { fx != nil ? "MetalFX" : attempted.isEmpty ? "直出" : "FX 回退" }','''    var fxState: String {
      directPreview ? "直出" : fx != nil ? "MetalFX" : attempted.isEmpty ? "直出" : "FX 回退"
    }''')
change('    deinit { if let ptr { closeMap(ptr) } }','''    // The last owner always releases on this queue, including the layer.
    func dispose() { queue.async { [self] in reset() } }
    deinit { assert(ptr == nil) }''')
change('    deinit { lease.revoke(); clock?.invalidate() }','''    private var retryOnResume = false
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
    }''')
change('    func retry() {\n      failure', '    func retry() {\n      retryOnResume = false\n      failure')
change('''        if enabled {
          lease = MapLease()''','''        if enabled {
          retryOnResume = displayed != nil
          lease = MapLease()''')
change('''              guard lease.active else { return }
              if status == 255 { self.fail(); return }''','''              if status == 255 {
                self.displayed = nil
                if lease.active { self.recoverOrFail() }
                return
              }
              guard lease.active else { return }
              if status & 2 == 0 { self.retryOnResume = false }''')
change('''          self.busy = false
          guard lease.active else {''','''          self.busy = false
          if ok == -4 || ok == -5 { self.displayed = nil }
          guard lease.active else {''')
change('            self.remaining = terrain\n', '            self.remaining = terrain\n            if terrain & 2 == 0 { self.retryOnResume = false }\n')
change('            if ok == -4 || ok == -2 || self.transientFailures >= 8 { self.fail() }','''            if ok == -4 { self.recoverOrFail() }
            else if ok == -2 || ok == -5 || self.transientFailures >= 8 { self.fail() }''')
change('.onDisappear { host.configure(choice, economy, false) }','.onDisappear { host.close() }')
# Invalidate on an old request before passing any depth to its callback.
change('request.viewport == self.viewport ? hits : nil','request.viewport == self.viewport && frame.epoch == self.epoch && self.choice == choice ? hits : nil')
p.write_text(s)
