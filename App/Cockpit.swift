import SwiftUI

/// Cockpit drawing units are relative to the centre of the lower console.
/// The stationary shell and the changing instruments have separate display lists.
struct Cockpit: View {
    let pose: Pose
    let grounded: Bool

    var body: some View {
        ZStack {
            CockpitShell()
            Canvas { context, size in
                let g = CabinGeometry(size)
                let speed = Int((pose.speed * 3.6).rounded())
                let height = Int(pose.y.rounded())
                let raw = CGFloat(pose.heading) * 180 / .pi
                let heading = (Int(raw.rounded()) % 360 + 360) % 360

                g.origin(&context)
                instruments(&context, speed: speed, altitude: height)
                context.translateBy(x: 0, y: -g.halfHeight)
                projection(&context, geometry: g, heading: heading, degrees: raw,
                           speed: speed, altitude: height)
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    private func instruments(_ ctx: inout GraphicsContext, speed: Int, altitude: Int) {
        readout(&ctx, x: -142, value: speed, span: 900, unit: "KM/H", title: "SPEED")
        readout(&ctx, x: 142, value: altitude, span: 1800, unit: "M", title: "ALT")

        let dial = Path(ellipseIn: CGRect(x: -40, y: -106, width: 80, height: 80))
        let bank = CGFloat(pose.bank)
        let elevation = max(-30, min(30, CGFloat(pose.pitch) * 55))
        var horizon = ctx
        horizon.clip(to: dial)
        horizon.translateBy(x: 0, y: -66)
        horizon.rotate(by: .radians(-Double(bank)))
        horizon.translateBy(x: 0, y: elevation)
        horizon.fill(Path(CGRect(x: -50, y: -80, width: 100, height: 80)),
                     with: .linearGradient(Gradient(colors: [Cabin.zenith,Cabin.sky]),
                                           startPoint: CGPoint(x:0,y:-44), endPoint:.zero))
        horizon.fill(Path(CGRect(x:-50,y:0,width:100,height:80)), with:.color(Cabin.earth))
        var ladder = Path()
        for i in -4...4 {
            let width: CGFloat = i == 0 ? 48 : (i.isMultiple(of:2) ? 12 : 6)
            ladder.segment(-width, CGFloat(i)*10, width, CGFloat(i)*10)
        }
        horizon.stroke(ladder, with:.color(.white.opacity(0.84)), lineWidth:1.3)
        ctx.stroke(dial, with:.color(Cabin.rim), lineWidth:1.3)
        var marker = Path()
        marker.segment(-30,-66,-10,-66)
        marker.addLine(to:CGPoint(x:-10,y:-61))
        marker.segment(30,-66,10,-66)
        marker.addLine(to:CGPoint(x:10,y:-61))
        marker.segment(-2,-66,2,-66)
        ctx.stroke(marker, with:.color(Cabin.ink), lineWidth:5)
        ctx.stroke(marker, with:.color(Cabin.amber), lineWidth:2.6)
        ctx.fill(Cabin.polygon([(-5,-104),(5,-104),(0,-97)]), with:.color(.white))

        let annunciator = grounded ? Cabin.amber : Cabin.mint
        ctx.fill(Path(ellipseIn:CGRect(x:-228,y:-113,width:6,height:6)),
                 with:.color(annunciator))
        ctx.caption(grounded ? "GROUND" : "FLIGHT", atX:-212, y:-110, size:12,
                    color:annunciator, anchor:.leading)
        ctx.caption(String(format:"BANK  %+.0f°",Double(bank) * 180 / .pi),
                    atX:228,y:-110,size:12,color:Cabin.silver,anchor:.trailing)
    }

    private func readout(_ ctx: inout GraphicsContext, x: CGFloat, value: Int,
                         span: CGFloat, unit: String, title: String) {
        ctx.caption(title,atX:x-58,y:-81,size:13,color:Cabin.mint,anchor:.leading)
        ctx.caption(unit,atX:x+58,y:-81,size:13,color:Cabin.silver,anchor:.trailing)
        ctx.caption(String(value),atX:x,y:-57,size:32,color:.white)
        let amount = min(1, max(0,CGFloat(value)/span))
        var inactive = Path(), active = Path()
        for i in 0..<20 {
            let left = x-59+CGFloat(i)*6
            let block = CGRect(x:left,y:-35,width:4,height:5)
            if CGFloat(i) < amount*20 { active.addRect(block) }
            else { inactive.addRect(block) }
        }
        ctx.fill(inactive, with:.color(Cabin.rim.opacity(0.56)))
        ctx.fill(active, with:.color(Cabin.mint))
    }

    private func projection(_ ctx: inout GraphicsContext, geometry g: CabinGeometry,
                            heading: Int, degrees: CGFloat, speed: Int, altitude: Int) {
        let top = -g.halfHeight*0.44
        let tape = Path(roundedRect:CGRect(x:-120,y:top-19,width:240,height:38),cornerRadius:7)
        ctx.fill(tape,with:.color(Cabin.ink.opacity(0.46)))
        var marks = Path()
        let slot = Int(floor(degrees / 5))
        for i in (slot-6)...(slot+6) {
            let x = (CGFloat(i*5) - degrees)*4
            guard abs(x) < 114 && abs(x) > 33 else { continue }
            marks.segment(x,top-11,x,top+(i.isMultiple(of:2) ? 4 : -3))
        }
        ctx.stroke(marks,with:.color(Cabin.mint.opacity(0.9)),lineWidth:1.7)
        ctx.fill(Cabin.polygon([(-4,top+10),(4,top+10),(0,top+15)]),with:.color(Cabin.mint))
        ctx.caption(String(format:"%03d°",heading),atX:0,y:top-3,size:18,color:Cabin.mint)

        // Match the cockpit camera. Its focal length is half the view height / 0.56.
        var glass = ctx
        glass.clip(to:Path(CGRect(x:-136,y:-79,width:272,height:159)))
        glass.rotate(by:.radians(-Double(pose.bank)))
        var horizon = Path()
        let offset = tan(CGFloat(pose.pitch))*g.halfHeight/0.56
        horizon.segment(-119,offset,-50,offset)
        horizon.segment(119,offset,50,offset)
        for i in -4...4 where i != 0 {
            let alpha = CGFloat(pose.pitch)-CGFloat(i)*(.pi/18)
            let y = tan(alpha)*g.halfHeight/0.56
            guard abs(y)<125 else { continue }
            for side: CGFloat in [-1,1] {
                horizon.segment(side*42,y,side*78,y)
                horizon.addLine(to:CGPoint(x:side*78,y:y+(i>0 ? 6 : -6)))
            }
        }
        glass.etched(horizon, thickness:1.6)
        var cue = Path()
        cue.segment(-32,0,-10,0)
        cue.addLine(to:CGPoint(x:0,y:6))
        cue.addLine(to:CGPoint(x:10,y:0))
        cue.addLine(to:CGPoint(x:32,y:0))
        ctx.etched(cue,thickness:2.4)

        for side: CGFloat in [-1,1] {
            let x = side*170
            var frame = Path()
            frame.segment(x-29,-16,x+29,-16)
            frame.addLine(to:CGPoint(x:x+29,y:16))
            frame.addLine(to:CGPoint(x:x-29,y:16))
            frame.closeSubpath()
            ctx.fill(frame,with:.color(Cabin.ink.opacity(0.56)))
            ctx.stroke(frame,with:.color(Cabin.mint.opacity(0.9)),lineWidth:1.4)
            ctx.caption(String(side < 0 ? speed : altitude),atX:x,y:0,size:19,color:Cabin.mint)
            let label = Path(roundedRect:CGRect(x:x-21,y:19,width:42,height:18),cornerRadius:4)
            ctx.fill(label,with:.color(Cabin.ink.opacity(0.53)))
            ctx.caption(side < 0 ? "KM/H" : "M",atX:x,y:28,size:13,color:Cabin.mint)
        }
    }
}

private struct CockpitShell: View {
    var body: some View {
        Canvas { ctx,size in
            let g = CabinGeometry(size)
            g.origin(&ctx)
            let edge = g.halfWidth
            let roof = -g.halfHeight*2
            for side: CGFloat in [-1,1] {
                var wall = ctx
                wall.scaleBy(x:side,y:1)
                var rail = Path()
                rail.move(to:CGPoint(x:edge*0.74,y:12))
                rail.addCurve(to:CGPoint(x:edge*0.90,y:roof-28),
                              control1:CGPoint(x:edge*0.98,y:roof*0.29),
                              control2:CGPoint(x:edge*1.05,y:roof*0.80))
                wall.stroke(rail,with:.color(Cabin.ink),lineWidth:32)
                wall.stroke(rail,with:.color(Cabin.rim),lineWidth:21)
                wall.stroke(rail,with:.color(Cabin.slate),lineWidth:18)
                wall.stroke(rail,with:.color(Cabin.ink.opacity(0.7)),lineWidth:7)
                let wing = Cabin.polygon([(188,-91),(edge*0.77,-83),(edge,-120),
                                          (edge,0),(188,0)])
                wall.metal(wing, from:-113,to:-18)
                wall.stroke(wing,with:.color(Cabin.rim),lineWidth:1.6)
                var ribs = Path()
                for i in 0..<6 {
                    let x: CGFloat = 280+CGFloat(i)*12
                    ribs.segment(x,-61,x+13,-31)
                }
                wall.stroke(ribs,with:.color(Cabin.ink),lineWidth:6)
            }

            let glass = Cabin.polygon([(-207,-112),(-224,roof*0.62),(-195,roof*0.755),
                                       (195,roof*0.755),(224,roof*0.62),(207,-112)])
            ctx.fill(glass,with:.linearGradient(Gradient(colors:[Cabin.mint.opacity(0.09),
                                                               Cabin.ink.opacity(0.02),
                                                               Cabin.mint.opacity(0.1)]),
                                                 startPoint:CGPoint(x:0,y:roof*0.755),
                                                 endPoint:CGPoint(x:0,y:-112)))
            ctx.stroke(glass,with:.color(Cabin.mint.opacity(0.34)),lineWidth:1.6)
            let shroud = Cabin.polygon([(-296,0),(-263,-103),(-221,-126),(-80,-126),
                                        (-62,-132),(62,-132),(80,-126),(221,-126),
                                        (263,-103),(296,0)])
            ctx.metal(shroud,from:-132,to:-5)
            ctx.stroke(shroud,with:.color(Cabin.ink),lineWidth:7)
            ctx.stroke(shroud,with:.color(Cabin.rim),lineWidth:2)
            let ledge = Cabin.polygon([(-260,-102),(-220,-123),(-76,-123),(-61,-129),
                                       (61,-129),(76,-123),(220,-123),(260,-102),
                                       (236,-104),(214,-118),(74,-118),(60,-123),
                                       (-60,-123),(-74,-118),(-214,-118),(-236,-104)])
            ctx.fill(ledge,with:.color(Cabin.silver.opacity(0.36)))
            for side: CGFloat in [-1,1] {
                let x: CGFloat = side*142
                let screen = Path(roundedRect:CGRect(x:x-70,y:-94,width:140,height:73),
                                  cornerRadius:6)
                ctx.stroke(screen,with:.color(Cabin.rim),lineWidth:7)
                ctx.stroke(screen,with:.color(Cabin.ink),lineWidth:5)
                ctx.fill(screen,with:.color(Cabin.screen))
                for y: CGFloat in [-83,-38] {
                    let x = side * (y == -83 ? 236 : 249)
                    let rim = Path(ellipseIn:CGRect(x:x-6,y:y-6,width:12,height:12))
                    ctx.fill(rim,with:.color(Cabin.ink))
                    ctx.stroke(rim,with:.color(Cabin.rim),lineWidth:1.1)
                    var slot = Path()
                    slot.segment(x-2,y+2,x+2,y-2)
                    ctx.stroke(slot,with:.color(Cabin.rim),lineWidth:1.5)
                }
            }
            let bezel = Path(ellipseIn:CGRect(x:-49,y:-115,width:98,height:98))
            ctx.fill(bezel,with:.color(Cabin.ink))
            ctx.stroke(bezel,with:.color(Cabin.rim),lineWidth:2)
            var ticks = Path()
            for i in -6...6 {
                let angle = CGFloat(i)*CGFloat.pi/12
                let r: CGFloat = i.isMultiple(of:2) ? 47 : 44
                ticks.segment(sin(angle)*41,-66-cos(angle)*41,sin(angle)*r,-66-cos(angle)*r)
            }
            ctx.stroke(ticks,with:.color(Cabin.silver),lineWidth:1.5)
        }
    }
}

private struct CabinGeometry {
    let scale: CGFloat
    let halfWidth, halfHeight: CGFloat
    init(_ size: CGSize) {
        scale = max(0.01,min(size.height/510,size.width/930))
        halfWidth = size.width/(2*scale)
        halfHeight = size.height/(2*scale)
    }
    func origin(_ ctx: inout GraphicsContext) {
        ctx.translateBy(x:halfWidth*scale,y:halfHeight*2*scale)
        ctx.scaleBy(x:scale,y:scale)
    }
}

private enum Cabin {
    static let ink = Color(red:0.03,green:0.05,blue:0.08)
    static let screen = Color(red:0.022,green:0.084,blue:0.108)
    static let slate = Color(red:0.15,green:0.20,blue:0.26)
    static let rim = Color(red:0.34,green:0.42,blue:0.48)
    static let silver = Color(red:0.76,green:0.84,blue:0.91)
    static let mint = Color(red:0.48,green:1,blue:0.8)
    static let amber = Color(red:1,green:0.73,blue:0.24)
    static let zenith = Color(red:0.03,green:0.23,blue:0.38)
    static let sky = Color(red:0.23,green:0.56,blue:0.69)
    static let earth = Color(red:0.47,green:0.26,blue:0.17)

    static func polygon(_ points: [(CGFloat,CGFloat)]) -> Path {
        var shape = Path()
        for (i,p) in points.enumerated() {
            let point = CGPoint(x:p.0,y:p.1)
            if i == 0 { shape.move(to:point) } else { shape.addLine(to:point) }
        }
        shape.closeSubpath()
        return shape
    }
}

private extension GraphicsContext {
    func caption(_ text:String, atX x:CGFloat, y:CGFloat, size:CGFloat, color:Color,
                 anchor:UnitPoint = .center) {
        let label = Text(verbatim:text).font(.system(size:size,weight:.semibold,design:.monospaced))
                                       .foregroundColor(color)
        draw(label,at:CGPoint(x:x,y:y),anchor:anchor)
    }

    func metal(_ path:Path, from:CGFloat, to:CGFloat) {
        let colors = [Cabin.rim,Cabin.slate,Cabin.ink,Cabin.slate]
        fill(path,with:.linearGradient(Gradient(colors:colors),startPoint:CGPoint(x:0,y:from),
                                       endPoint:CGPoint(x:0,y:to)))
    }

    func etched(_ path:Path, thickness:CGFloat) {
        stroke(path,with:.color(Cabin.ink.opacity(0.58)),lineWidth:thickness+2)
        stroke(path,with:.color(Cabin.mint.opacity(0.9)),lineWidth:thickness)
    }
}

private extension Path {
    mutating func segment(_ x:CGFloat, _ y:CGFloat, _ toX:CGFloat, _ toY:CGFloat) {
        move(to:CGPoint(x:x,y:y))
        addLine(to:CGPoint(x:toX,y:toY))
    }
}
