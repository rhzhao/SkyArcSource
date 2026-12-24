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
@main struct MapMatrix {
 static func main() {
   let e=Engine()
   let viewport=CGSize(width:1024,height:640)
   let screen=CGSize(width:1536,height:960)
   e.layer.frame=CGRect(origin:.zero,size:viewport)
   e.layer.drawableSize=viewport
   e.layer.maximumDrawableCount=3
   e.queue.async {
    let lease=MapLease()
    var cam=Camera()
    cam.y=558; cam.yaw=2; cam.pitch = -19
    var count=0
    for period in [1,2,3,0] {
      for (light,drag) in [(false,false),(true,false),(true,true),(true,false),(false,true),(false,false)] {
        autoreleasepool {
          var pick:[Float]=[0.5,0.5,0.0]
          let status=e.render(Selection(period:period),light,cam,1.0,drag,viewport,screen,&pick,lease)
          guard status==1, pick[2]>0 else { fatalError("status \(status), pick \(pick)") }
          var settled=false
          for _ in 0..<600 {
            let pending=e.pendingTerrain(cam,pump:true)
            if pending==0 {settled=true;break}
            if pending>3 { fatalError("unexpected pending \(pending)") }
            Thread.sleep(forTimeInterval:0.008)
          }
          let direct=light && drag
          print("period=\(period) economy=\(light) preview=\(drag) \(e.fxState) \(e.layer.drawableSize) depth=\(pick[2]) settled=\(settled)")
          fflush(stdout)
          precondition(settled && e.layer.drawableSize==(direct ? viewport : screen))
          precondition(e.fxState == (direct ? "直出":"MetalFX"))
          count += 1
        }
      }
    }
    e.reset()
    print("\(count) frames OK")
    exit(0)
   }
   dispatchMain()
 }
}
#endif
