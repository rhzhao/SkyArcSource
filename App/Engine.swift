import SwiftUI
import MetalKit

enum Phase { case ready, flying, paused, finished }

final class Session: ObservableObject {
    @Published var phase: Phase = .ready
    @Published var cockpit = false
    @Published var hud = Snapshot()
    @Published var fps = 0
    @Published var problem: String?
    @Published private(set) var best = UserDefaults.standard.float(forKey:"bay.best.v1")
    @Published var throttle: Float = 0
    var stick = SIMD2<Float>.zero
    var keys = Set<UInt16>()
    private let flight = flightCreate()!
    private var last: Double?
    private var hudTime = 0.0, sample = 0.0
    private var frames = 0

    init() { hud = flightUpdate(flight,Stick(),0) }
    deinit { flightDestroy(flight) }

    func clear() {
        keys.removeAll()
        stick = .zero
        last = nil
        frames = 0
        sample = 0
        fps = 0
    }

    func toggle() {
        if phase == .finished { reset() }
        phase = phase == .flying ? .paused : .flying
        clear()
    }

    func reset() {
        flightReset(flight)
        hud = flightUpdate(flight,Stick(),0)
        throttle = 0
        phase = .ready
        clear()
    }

    func frame(_ now: Double) -> Snapshot {
        guard phase == .flying else { return hud }
        let elapsed = now - (last ?? now)
        last = now
        func held(_ code: UInt16) -> Float { keys.contains(code) ? 1 : 0 }
        let input = Stick(roll: stick.x + held(124)-held(123),
                          pitch: stick.y + held(126)-held(125),
                          throttle: throttle + held(13)-held(1))
        let state = flightUpdate(flight,input,elapsed)
        frames += 1
        if now - sample >= 1 {
            if sample != 0 { fps = Int((Double(frames)/(now-sample)).rounded()) }
            frames = 0
            sample = now
        }
        if now-hudTime >= 1.0/20 || state.finished != 0 || state.retries != hud.retries {
            hudTime = now
            hud = state
        }
        if state.finished != 0 {
            if best == 0 || state.seconds < best {
                best = state.seconds
                UserDefaults.standard.set(best,forKey:"bay.best.v1")
            }
            phase = .finished
            clear()
        }
        return state
    }
}

private struct Uniforms {
    var eye, right, up, forward: V4
    var position, wing, roof, nose: V4
    var gate, optics: V4
}

private func axes(_ heading: Float, _ pitch: Float, _ bank: Float) -> (V4,V4,V4) {
    let x = V3(cos(heading),0,-sin(heading))
    let z = V3(sin(heading)*cos(pitch),sin(pitch),cos(heading)*cos(pitch))
    let y = cross(z,x)
    return (V4(x*cos(bank)-y*sin(bank),0),V4(y*cos(bank)+x*sin(bank),0),V4(z,0))
}

final class Renderer: NSObject, MTKViewDelegate {
    private let pipeline: MTLRenderPipelineState
    private let depth: MTLDepthStencilState
    private let queue: MTLCommandQueue
    private let valley, aircraft, ring: Mesh
    private let game: Session

    init(device: MTLDevice, game: Session) throws {
        self.game = game
        guard let url = Bundle.main.url(forResource:"Scene",withExtension:"msl"),
              let queue = device.makeCommandQueue() else { throw CocoaError(.fileReadUnknown) }
        self.queue = queue
        let library = try device.makeLibrary(source:String(contentsOf:url, encoding:.utf8),options:nil)
        let desc = MTLRenderPipelineDescriptor()
        desc.vertexFunction = library.makeFunction(name:"scene")
        desc.fragmentFunction = library.makeFunction(name:"paint")
        desc.colorAttachments[0].pixelFormat = .bgra8Unorm
        desc.depthAttachmentPixelFormat = .depth32Float
        pipeline = try device.makeRenderPipelineState(descriptor:desc)
        let test = MTLDepthStencilDescriptor()
        test.depthCompareFunction = .lessEqual
        test.isDepthWriteEnabled = true
        depth = device.makeDepthStencilState(descriptor:test)!
        valley = Mesh.valley(device)
        aircraft = Mesh.aircraft(device)
        ring = Mesh.ring(device)
        super.init()
    }

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        guard let pass = view.currentRenderPassDescriptor, let drawable = view.currentDrawable,
              let buffer = queue.makeCommandBuffer() else { return }
        // Sky fills any uncovered pixel. Depth has no consumers after this pass.
        pass.colorAttachments[0].loadAction = .dontCare
        pass.depthAttachment.storeAction = .dontCare
        guard let enc = buffer.makeRenderCommandEncoder(descriptor:pass) else { return }
        let state = game.frame(CACurrentMediaTime())
        let p = state.pose, inside = game.cockpit
        let pos = V4(p.x,p.y,p.z,1)
        let (wing,roof,nose) = axes(p.heading,p.pitch,p.bank)
        let (right,up,forward) = axes(p.heading,p.pitch-(inside ? 0 : 0.15),p.bank*(inside ? 1 : 0.31))
        let cameraUp = axes(p.heading,p.pitch,0).1
        let eye = inside ? pos+roof*1.7+nose*3 : pos-nose*26+cameraUp*10
        let aspect = Float(drawable.texture.width)/Float(drawable.texture.height)
        var u = Uniforms(eye:eye,right:right,up:up,forward:forward,
                         position:pos,wing:wing,roof:roof,nose:nose,
                         gate:.zero,optics:V4(aspect,0.56,0,state.seconds))
        enc.setRenderPipelineState(pipeline)
        enc.setDepthStencilState(depth)
        func uniforms(_ mode: Float) {
            u.optics.z = mode
            enc.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            enc.setFragmentBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
        }
        func drawMesh(_ mesh: Mesh, _ mode: Float) {
            uniforms(mode)
            enc.setVertexBuffer(mesh.vertices,offset:0,index:0)
            enc.drawIndexedPrimitives(type:.triangle,indexCount:mesh.count,indexType:.uint32,
                                      indexBuffer:mesh.indices,indexBufferOffset:0)
        }
        if !inside { drawMesh(aircraft,3) }
        drawMesh(valley,1)
        for i in state.passed..<min(state.passed+3,Int32(RouteLength)) {
            let g = routeGate(i)
            u.gate = V4(g.x,g.y,g.z,g.radius)
            drawMesh(ring,2)
        }
        uniforms(0)
        enc.drawPrimitives(type:.triangle,vertexStart:0,vertexCount:3)
        enc.endEncoding()
        buffer.present(drawable)
        buffer.commit()
    }
}
