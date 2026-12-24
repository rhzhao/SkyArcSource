import Metal
import simd

// Both runtime and offscreen tests use this exact CPU / MSL layout.
struct Uniforms {
    var eye, right, up, forward: V4
    var position, wing, roof, nose: V4
    var gate, optics, light, weather: V4
    var closeSun = V4.zero, distantSun = V4.zero
    // x: shadow pass (0 main, 1 near, 2 far), y: march samples,
    // z: target width, w: feature mask for reproducible offscreen tests.
    var graphics = V4(0, 0, 0, 7)
    var range = V4(8192,990,0,0) // atmosphere and fine mesh cutoffs in metres
}

struct RenderProfile {
    let samples, cloudWidth, steps, localSize, closeSize, farSize: Int

    init(_ device: MTLDevice, economy: Bool = false, antialias: Bool = true) {
        #if os(iOS)
        let options = [2,4]
        localSize = 512
        closeSize = 1024
        farSize = 1536
        cloudWidth = 672
        steps = 16
        #else
        let options = economy ? [2,4] : [4,2]
        localSize = economy ? 512 : 1024
        closeSize = economy ? 1024 : 2048
        farSize = economy ? 1536 : 2048
        cloudWidth = economy ? 672 : 1024
        steps = economy ? 16 : 26
        #endif
        samples = antialias ? options.first(where: { device.supportsTextureSampleCount($0) }) ?? 1 : 1
    }
}

// The drawable stays single sampled. Tile-local depth and multisample colour
// are discarded at the end of the scene pass, before SwiftUI composites the HUD.
final class SceneTargets {
    private var depth: MTLTexture?
    private var color: MTLTexture?
    private(set) var sky: MTLTexture?
    private let device: MTLDevice
    private let profile: RenderProfile

    init(_ device: MTLDevice, _ profile: RenderProfile) {
        self.device = device
        self.profile = profile
    }

    private func attachment(_ format: MTLPixelFormat, _ width: Int, _ height: Int) -> MTLTexture? {
        let target = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:format,width:width,height:height,mipmapped:false)
        target.usage = .renderTarget
        target.sampleCount = profile.samples
        if profile.samples>1 { target.textureType = .type2DMultisample }
        #if targetEnvironment(simulator)
        target.storageMode = .private
        #else
        target.storageMode = device.supportsFamily(.apple1) ? .memoryless : .private
        #endif
        return device.makeTexture(descriptor:target)
    }

    func pass(for output: MTLTexture) -> MTLRenderPassDescriptor? {
        let w = output.width, h = output.height
        if depth?.width != w || depth?.height != h {
            guard let z = attachment(.depth32Float,w,h) else { return nil }
            let multi = profile.samples>1 ? attachment(.bgra8Unorm,w,h) : nil
            guard profile.samples==1 || multi != nil else { return nil }
            // A bounded, reduced-resolution radiance+opacity buffer, never a
            // full-resolution history or a second copy of the game viewport.
            let scale = min(0.5,Float(profile.cloudWidth)/Float(max(w,h)))
            let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba16Float,
                width:max(1,Int(Float(w)*scale)),height:max(1,Int(Float(h)*scale)),mipmapped:false)
            desc.storageMode = .private
            desc.usage = [.shaderRead,.shaderWrite]
            guard let sky = device.makeTexture(descriptor:desc) else { return nil }
            self.sky = sky
            self.depth = z
            self.color = multi
        }
        let pass = MTLRenderPassDescriptor()
        let c = pass.colorAttachments[0]!
        c.texture = color ?? output
        c.loadAction = .dontCare
        c.storeAction = color == nil ? .store : .multisampleResolve
        if color != nil { c.resolveTexture = output }
        pass.depthAttachment.texture = depth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.clearDepth = 0
        pass.depthAttachment.storeAction = .dontCare
        return pass
    }
}

// All textures are generated offline on the device. Encoding the bake on the
// draw queue guarantees the first draw sees the mip chain without a CPU fence.
final class Lighting {
    let local, close, distant, relief, density: MTLTexture
    let localPipeline, worldPipeline: MTLRenderPipelineState
    private let march: MTLComputePipelineState
    let profile: RenderProfile

    init(_ device:MTLDevice, library:MTLLibrary, queue:MTLCommandQueue, profile:RenderProfile) throws {
        self.profile = profile
        func texture(_ descriptor:MTLTextureDescriptor, _ name:String) throws -> MTLTexture {
            descriptor.storageMode = .private
            guard let tex = device.makeTexture(descriptor:descriptor) else { throw CocoaError(.featureUnsupported) }
            tex.label = name
            return tex
        }
        func shadow(_ size:Int,_ label:String) throws -> MTLTexture {
            let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.depth16Unorm,
                width:size,height:size,mipmapped:false)
            d.usage = [.renderTarget,.shaderRead]
            return try texture(d,label)
        }
        func caster(_ name:String) throws -> MTLRenderPipelineState {
            let d = MTLRenderPipelineDescriptor()
            d.vertexFunction = library.makeFunction(name:name)
            d.depthAttachmentPixelFormat = .depth16Unorm
            return try device.makeRenderPipelineState(descriptor:d)
        }
        func compute(_ name:String) throws -> MTLComputePipelineState {
            guard let fn = library.makeFunction(name:name) else { throw CocoaError(.fileReadCorruptFile) }
            return try device.makeComputePipelineState(function:fn)
        }
        local = try shadow(profile.localSize,"Aircraft")
        close = try shadow(profile.closeSize,"Near landscape")
        distant = try shadow(profile.farSize,"Distant landscape")
        localPipeline = try caster("silhouette")
        worldPipeline = try caster("scene")
        march = try compute("integrateClouds")
        let detail = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:1024,height:1024,mipmapped:true)
        detail.usage = [.shaderRead,.shaderWrite]
        relief = try texture(detail,"Rock and soil material")
        let volume = MTLTextureDescriptor()
        volume.textureType = .type3D
        volume.pixelFormat = .rg8Unorm
        volume.width = 96
        volume.height = 96
        volume.depth = 96
        volume.usage = [.shaderRead,.shaderWrite]
        density = try texture(volume,"Periodic cloud volume")
        guard let buffer = queue.makeCommandBuffer(), let bake = buffer.makeComputeCommandEncoder()
        else { throw CocoaError(.featureUnsupported) }
        bake.setComputePipelineState(try compute("bakeRelief"))
        bake.setTexture(relief,index:0)
        Self.dispatch(bake,relief)
        bake.setComputePipelineState(try compute("bakeDensity"))
        bake.setTexture(density,index:0)
        Self.dispatch(bake,density)
        bake.endEncoding()
        guard let blit = buffer.makeBlitCommandEncoder() else { throw CocoaError(.featureUnsupported) }
        blit.generateMipmaps(for:relief)
        blit.endEncoding()
        buffer.commit()
    }

    // dispatchThreadgroups also works on devices without nonuniform grids.
    private static func dispatch(_ encoder:MTLComputeCommandEncoder,_ output:MTLTexture) {
        encoder.dispatchThreadgroups(MTLSize(width:(output.width+7)/8,height:(output.height+7)/8,depth:output.depth),
                                     threadsPerThreadgroup:MTLSize(width:8,height:8,depth:1))
    }

    func clouds(_ buffer:MTLCommandBuffer,_ u:inout Uniforms, sky:MTLTexture) -> Bool {
        guard let encoder = buffer.makeComputeCommandEncoder() else { return false }
        encoder.label = "Integrate cloud radiance"
        encoder.setComputePipelineState(march)
        encoder.setBytes(&u,length:MemoryLayout<Uniforms>.stride,index:0)
        encoder.setTexture(density,index:0)
        encoder.setTexture(sky,index:1)
        Self.dispatch(encoder,sky)
        encoder.endEncoding()
        return true
    }

    func beginShadow(_ buffer:MTLCommandBuffer, map:MTLTexture, depth:MTLDepthStencilState) -> MTLRenderCommandEncoder? {
        let pass = MTLRenderPassDescriptor()
        pass.depthAttachment.texture = map
        pass.depthAttachment.clearDepth = 0
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .store
        guard let encoder = buffer.makeRenderCommandEncoder(descriptor:pass) else { return nil }
        encoder.label = map.label
        encoder.setRenderPipelineState(map === local ? localPipeline : worldPipeline)
        encoder.setDepthStencilState(depth)
        return encoder
    }

    func bind(_ encoder:MTLRenderCommandEncoder, sky:MTLTexture) {
        encoder.setFragmentTexture(local,index:0)
        encoder.setFragmentTexture(close,index:1)
        encoder.setFragmentTexture(distant,index:2)
        encoder.setFragmentTexture(relief,index:3)
        encoder.setFragmentTexture(density,index:4)
        encoder.setFragmentTexture(sky,index:5)
    }
}
