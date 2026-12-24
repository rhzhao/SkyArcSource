import MetalKit
import SwiftUI

#if os(macOS)
typealias PlatformView = NSViewRepresentable
final class Surface: MTKView {
    weak var session: Session?
    override var acceptsFirstResponder: Bool { true }
    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        window?.makeFirstResponder(self)
    }
    override func mouseDown(with event: NSEvent) { window?.makeFirstResponder(self) }
    override func keyDown(with event: NSEvent) {
        if event.modifierFlags.contains(.command) { super.keyDown(with:event); return }
        if event.isARepeat { return }
        if session?.showAtlas == true {
            if [5,53].contains(event.keyCode) { session?.map() }
            return
        }
        switch event.keyCode {
        case 5: session?.map()
        case 17: if let g = session { g.conditions.nextTime(g.hud.seconds) }
        case 16: session?.conditions.nextWeather()
        case 11: if let g = session { g.conditions.toggleCycle(g.hud.seconds) }
        case 49: session?.toggle()
        case 8: session?.cockpit.toggle()
        case 46: session?.mute()
        case 18...21: session?.select(FlightMode.allCases[Int(event.keyCode)-18])
        case 15: session?.reset()
        case 13,1,123...126: session?.keys.insert(event.keyCode)
        default: super.keyDown(with:event)
        }
    }
    override func keyUp(with event: NSEvent) { session?.keys.remove(event.keyCode) }
    override func resignFirstResponder() -> Bool {
        session?.clear()
        return true
    }
}
#else
typealias PlatformView = UIViewRepresentable
final class Surface: MTKView {}
#endif

struct FlightView: PlatformView {
    let game: Session
    var active: Bool
    var inside: Bool
    var mode: FlightMode
    var phase: Phase
    var conditions: Conditions
    var region: Int

    final class Owner { var renderer: Renderer? }
    func makeCoordinator() -> Owner { Owner() }
    func make(_ context: Context) -> Surface {
        let view = Surface(frame:.zero,device:MTLCreateSystemDefaultDevice())
        view.colorPixelFormat = .bgra8Unorm
        view.depthStencilPixelFormat = .depth32Float
        view.clearDepth = 0
        view.preferredFramesPerSecond = 60
        view.isPaused = true
        view.enableSetNeedsDisplay = true
        #if os(macOS)
        view.session = game
        #endif
        do {
            guard let device = view.device else { throw CocoaError(.featureUnsupported) }
            context.coordinator.renderer = try Renderer(device:device,game:game)
            view.delegate = context.coordinator.renderer
        } catch {
            DispatchQueue.main.async { game.problem = error.localizedDescription }
        }
        return view
    }
    func refresh(_ view: Surface) {
        if view.isPaused == active {
            view.enableSetNeedsDisplay = !active
            view.isPaused = !active
        }
        if !active {
            #if os(macOS)
            view.needsDisplay = true
            #else
            view.setNeedsDisplay()
            #endif
        }
    }
    #if os(macOS)
    func makeNSView(context:Context) -> Surface { make(context) }
    func updateNSView(_ view:Surface, context:Context) { refresh(view) }
    #else
    func makeUIView(context:Context) -> Surface { make(context) }
    func updateUIView(_ view:Surface, context:Context) { refresh(view) }
    #endif
}
