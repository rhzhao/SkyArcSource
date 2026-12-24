#if canImport(MetalFX) && (os(iOS) || os(macOS))
  import Metal
  import MetalFX
  import QuartzCore

  // Apple scene upscaling. The SwiftUI flight instruments stay at screen resolution.
  final class FlightFX {
    let output: CGSize
    private let spatial: MTLFXSpatialScaler
    private let target: MTLTexture
    private let display: MTLRenderPipelineState
    private var lastSubmission: MTLCommandBuffer?
    var failed: Bool { lastSubmission?.status == .error }
    var inFlight: Bool {
      guard let status = lastSubmission?.status else { return false }
      return status != .completed && status != .error
    }

    init?(device: MTLDevice, input: CGSize, output: CGSize, format: MTLPixelFormat) {
      guard MTLFXSpatialScalerDescriptor.supportsDevice(device),
        input.width > 0, input.height > 0, output.width > input.width, output.height > input.height,
        let lib = try? device.makeLibrary(source: Self.shader, options: nil)
      else { return nil }
      let p = MTLRenderPipelineDescriptor()
      p.colorAttachments[0].pixelFormat = format
      p.vertexFunction = lib.makeFunction(name: "screen")
      p.fragmentFunction = lib.makeFunction(name: "resolve")
      guard let display = try? device.makeRenderPipelineState(descriptor: p) else { return nil }

      let d = MTLFXSpatialScalerDescriptor()
      d.inputWidth = Int(input.width)
      d.inputHeight = Int(input.height)
      d.outputWidth = Int(output.width)
      d.outputHeight = Int(output.height)
      // Both endpoints use the same sRGB format as the tone-mapped scene.
      d.colorTextureFormat = format
      d.outputTextureFormat = format
      d.colorProcessingMode = .perceptual
      guard let scaler = d.makeSpatialScaler(device: device) else { return nil }
      let desc = MTLTextureDescriptor.texture2DDescriptor(
        pixelFormat: format, width: d.outputWidth, height: d.outputHeight, mipmapped: false)
      desc.storageMode = .private
      desc.usage = scaler.outputTextureUsage.union(.shaderRead)
      guard let target = device.makeTexture(descriptor: desc) else { return nil }
      self.spatial = scaler
      self.output = output
      self.target = target
      self.display = display
    }

    // Unchanged contract for Atlas: any outcome other than a presentation is false.
    func submit(_ f: ArcFXFrame, _ layer: CAMetalLayer) -> Bool {
      present(f, layer) == .presented
    }

    enum Outcome { case presented, noDrawable, failed }
    // A missing drawable is transient (timeout, all drawables in flight,
    // backgrounding). Callers may drop that frame and keep the scaler.
    func present(_ f: ArcFXFrame, _ layer: CAMetalLayer, active: () -> Bool = { true }) -> Outcome {
      guard let q = f.queue, let c = f.color,
        let queue = Unmanaged<AnyObject>.fromOpaque(q).takeUnretainedValue() as? MTLCommandQueue,
        let color = Unmanaged<AnyObject>.fromOpaque(c).takeUnretainedValue() as? MTLTexture,
        let cmd = queue.makeCommandBuffer()
      else { return .failed }
      guard active(), let drawable = layer.nextDrawable(), active() else { return .noDrawable }
      spatial.colorTexture = color
      spatial.outputTexture = target
      spatial.encode(commandBuffer: cmd)
      let p = MTLRenderPassDescriptor()
      p.colorAttachments[0].texture = drawable.texture
      p.colorAttachments[0].loadAction = .dontCare
      p.colorAttachments[0].storeAction = .store
      guard let enc = cmd.makeRenderCommandEncoder(descriptor: p) else { return .failed }
      enc.setRenderPipelineState(display)
      enc.setFragmentTexture(target, index: 0)
      enc.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
      enc.endEncoding()
      guard active() else { return .noDrawable }
      cmd.present(drawable)
      lastSubmission = cmd
      cmd.addCompletedHandler { buffer in
        if let error = buffer.error {
          MapTrace.shared.event("metalFXError", error.localizedDescription)
        }
      }
      cmd.commit()
      return .presented
    }

    private static let shader = """
      #include <metal_stdlib>
      using namespace metal;
      struct Screen {float4 pos [[position]]; float2 uv;};
      vertex Screen screen(uint i [[vertex_id]]) {
        float2 uv = float2((i<<1)&2, i&2);
        return {float4(uv*float2(2,-2)+float2(-1,1),0,1),uv};
      }
      fragment half4 resolve(Screen v [[stage_in]],texture2d<half> image [[texture(0)]]) {
        constexpr sampler s(filter::linear, address::clamp_to_edge);
        return half4(image.sample(s,v.uv).rgb,1);
      }
      """
  }
#endif

#if !canImport(MetalFX) && (os(iOS) || os(macOS))
  // iOS Simulator SDKs without MetalFX present the same base image directly.
  import Metal
  import QuartzCore
  final class FlightFX {
    init?(device: MTLDevice, input: CGSize, output: CGSize, format: MTLPixelFormat) { return nil }
    var failed: Bool { true }
    var inFlight: Bool { false }
    func submit(_ frame: ArcFXFrame, _ layer: CAMetalLayer) -> Bool { false }
    enum Outcome { case presented, noDrawable, failed }
    func present(_ frame: ArcFXFrame, _ layer: CAMetalLayer, active: () -> Bool = { true }) -> Outcome { .failed }
  }
#endif
