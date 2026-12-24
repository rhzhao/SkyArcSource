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
        horizon.fill(Path(CGRect(x:-50,y:0,width:100,height:80)),
                     with:.linearGradient(Gradient(colors:[Cabin.earth,Cabin.ink]),
                                          startPoint:.zero,endPoint:CGPoint(x:0,y:70)))
        var ladder = Path()
        for i in -4...4 {
            let width: CGFloat = i == 0 ? 48 : (i.isMultiple(of:2) ? 12 : 6)
            ladder.segment(-width, CGFloat(i)*10, width, CGFloat(i)*10)
        }
        horizon.stroke(ladder, with:.color(.white.opacity(0.84)), lineWidth:1.3)
        // The lens catches a highlight while the horizon rotates behind it.
        ctx.fill(dial, with:.radialGradient(Gradient(colors:[.clear,.black.opacity(0.48)]),
                                           center:CGPoint(x:0,y:-65),startRadius:30,endRadius:41))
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
        let lamp = CGPoint(x:-219,y:-109)
        ctx.fill(Path(ellipseIn:CGRect(x:-229,y:-119,width:20,height:20)),
                 with:.radialGradient(Gradient(colors:[annunciator.opacity(0.6),.clear]),
                                      center:lamp,startRadius:1,endRadius:10))
        ctx.fill(Path(ellipseIn:CGRect(x:-221.8,y:-111.8,width:5.6,height:5.6)),
                 with:.color(annunciator))
        ctx.caption(grounded ? "GROUND" : "FLIGHT", atX:-209, y:-109, size:12,
                    color:annunciator, anchor:.leading)
        ctx.caption(String(format:"BANK  %+.0f°",Double(bank) * 180 / .pi),
                    atX:222,y:-109,size:12,color:Cabin.silver,anchor:.trailing)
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
        ctx.fill(tape,with:.color(Cabin.ink.opacity(0.52)))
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
            for side: CGFloat in [-1,1] {
                var wall = ctx
                wall.scaleBy(x:side,y:1)
                sidewall(&wall, edge:g.halfWidth, roof:-g.halfHeight*2)
            }
            windscreen(&ctx,roof:-g.halfHeight*2)
            console(&ctx)
            let bezel = Path(ellipseIn:CGRect(x:-51,y:-117,width:102,height:102))
            ctx.stroke(bezel,with:.color(.black),lineWidth:6)
            ctx.stroke(bezel,with:.linearGradient(Gradient(colors:[Cabin.silver,Cabin.rim,
                                                                  Cabin.ink,Cabin.rim]),
                                                  startPoint:CGPoint(x:-12,y:-117),
                                                  endPoint:CGPoint(x:15,y:-15)),lineWidth:3)
            ctx.fill(bezel,with:.color(Cabin.ink))
            var ticks = Path()
            for i in -6...6 {
                let angle = CGFloat(i)*CGFloat.pi/12
                let r: CGFloat = i.isMultiple(of:2) ? 47 : 44
                ticks.segment(sin(angle)*41,-66-cos(angle)*41,sin(angle)*r,-66-cos(angle)*r)
            }
            ctx.stroke(ticks,with:.color(Cabin.silver),lineWidth:1.5)
        }
    }

    private func sidewall(_ ctx: inout GraphicsContext, edge:CGFloat, roof:CGFloat) {
        // The arch and its fasteners share the same cubic even on very wide displays.
        let a = CGPoint(x:edge*0.74,y:12), b = CGPoint(x:edge*0.98,y:roof*0.29)
        let c = CGPoint(x:edge*1.05,y:roof*0.80), d = CGPoint(x:edge*0.90,y:roof-28)
        var rail = Path()
        rail.move(to:a)
        rail.addCurve(to:d,control1:b,control2:c)
        ctx.stroke(rail,with:.color(Cabin.ink),lineWidth:32)
        ctx.stroke(rail,with:.linearGradient(Gradient(colors:[Cabin.silver,Cabin.slate,
                                                              Cabin.rim,Cabin.ink,Cabin.rim]),
                                              startPoint:d,endPoint:a),lineWidth:27)
        ctx.stroke(rail,with:.color(Cabin.ink),lineWidth:24)
        ctx.stroke(rail,with:.color(Cabin.slate),lineWidth:15)
        ctx.stroke(rail,with:.color(Cabin.ink.opacity(0.5)),lineWidth:12)
        ctx.stroke(rail,with:.color(Cabin.silver.opacity(0.56)),
                   style:StrokeStyle(lineWidth:21,dash:[1.1,79]))
        for j in 0..<6 {
            let t = 0.25 + CGFloat(j)*0.134, u = 1-t
            let x = a.x*u*u*u + 3*b.x*t*u*u + 3*c.x*t*t*u + d.x*t*t*t
            let y = a.y*u*u*u + 3*b.y*t*u*u + 3*c.y*t*t*u + d.y*t*t*t
            ctx.fastener(x,y)
        }

        let corner = edge*0.77
        let wing = Cabin.polygon([(188,-91),(corner,-83),(edge,-120),(edge,0),(188,0)])
        ctx.metal(wing, from:-117,to:-4)
        ctx.stroke(wing,with:.color(Cabin.ink),lineWidth:6)
        ctx.stroke(wing,with:.color(Cabin.rim),lineWidth:1)
        let seal = Cabin.polygon([(244,-87),(corner,-80),(edge,-116),
                                  (edge,-101),(corner,-68),(244,-76)])
        ctx.fill(seal,with:.color(Cabin.ink))
        ctx.stroke(seal,with:.color(Cabin.rim.opacity(0.6)),lineWidth:1)
        let inset = Cabin.polygon([(262,-68),(corner,-62),(edge,-94),
                                   (edge,-10),(288,-10)])
        ctx.fill(inset,with:.color(Cabin.slate.opacity(0.7)))
        ctx.stroke(inset,with:.color(.black),lineWidth:2)
        let grille = Path(roundedRect:CGRect(x:289,y:-58,width:66,height:39),cornerRadius:5)
        ctx.stroke(grille,with:.color(Cabin.rim),lineWidth:1.2)
        ctx.fill(grille,with:.color(Cabin.ink))
        var louvers = Path()
        for j in 0..<6 {
            let y = CGFloat(j)*5-53
            louvers.segment(293,y,351,y)
        }
        ctx.stroke(louvers,with:.color(Cabin.slate),lineWidth:2.6)
        ctx.stroke(louvers,with:.color(Cabin.rim.opacity(0.8)),lineWidth:0.65)
        // Keep both touch controls on uncluttered surfaces on iPhone.
        #if os(macOS)
        ctx.knob(x:393,y:-39,radius:18,angle:0.70)
        #endif
        ctx.fastener(edge-14,-79)
        ctx.fastener(edge-14,-22)
    }

    private func windscreen(_ ctx: inout GraphicsContext, roof:CGFloat) {
        let top = roof*0.77
        let glass = Cabin.polygon([(-207,-112),(-224,roof*0.62),(-195,top),
                                   (195,top),(224,roof*0.62),(207,-112)])
        ctx.fill(glass,with:.linearGradient(Gradient(colors:[Cabin.mint.opacity(0.14),
                                                             Cabin.ink.opacity(0.025),
                                                             Cabin.mint.opacity(0.08)]),
                                            startPoint:CGPoint(x:0,y:top),
                                            endPoint:CGPoint(x:0,y:-112)))
        ctx.stroke(glass,with:.color(Cabin.ink.opacity(0.24)),lineWidth:3)
        ctx.stroke(glass,with:.color(Cabin.mint.opacity(0.53)),lineWidth:1.25)
        var sheen = ctx
        sheen.clip(to:glass)
        let reflection = Cabin.polygon([(-226,top),(40,top),(-152,-136),(-231,-129)])
        sheen.fill(reflection,with:.linearGradient(Gradient(colors:[.white.opacity(0.095),.clear]),
                                                    startPoint:CGPoint(x:-227,y:top),
                                                    endPoint:CGPoint(x:-90,y:-164)))
        for side:CGFloat in [-1,1] {
            var support = ctx
            support.scaleBy(x:side,y:1)
            let flange = Cabin.polygon([(189,-121),(194,-143),(215,-143),(232,-118)])
            support.metal(flange,from:-144,to:-118)
            support.stroke(flange,with:.color(Cabin.ink),lineWidth:2)
            support.fastener(205,-135)
        }
    }

    private func console(_ ctx: inout GraphicsContext) {
        let shroud = Cabin.polygon([(-296,0),(-263,-103),(-221,-126),(-80,-126),
                                    (-62,-132),(62,-132),(80,-126),(221,-126),
                                    (263,-103),(296,0)])
        ctx.metal(shroud,from:-134,to:0)
        ctx.stroke(shroud,with:.color(Cabin.ink),lineWidth:7)
        ctx.stroke(shroud,with:.color(Cabin.rim),lineWidth:1.5)
        let lip = Cabin.polygon([(-260,-102),(-220,-123),(-76,-123),(-61,-129),
                                 (61,-129),(76,-123),(220,-123),(260,-102),
                                 (236,-104),(214,-118),(74,-118),(60,-123),
                                 (-60,-123),(-74,-118),(-214,-118),(-236,-104)])
        ctx.fill(lip,with:.linearGradient(Gradient(colors:[Cabin.rim,Cabin.silver,
                                                          Cabin.slate,Cabin.rim,Cabin.slate]),
                                          startPoint:CGPoint(x:-260,y:0),endPoint:CGPoint(x:260,y:0)))
        for side:CGFloat in [-1,1] {
            var panel = ctx
            panel.scaleBy(x:side,y:1)
            let plate = Cabin.polygon([(59,-105),(72,-117),(223,-117),(255,-99),
                                       (284,-4),(59,-4)])
            panel.stroke(plate,with:.color(.black),lineWidth:2.4)
            panel.metal(plate,from:-136,to:6)
            panel.stroke(plate,with:.color(Cabin.rim.opacity(0.6)),lineWidth:0.8)
            let display = Path(roundedRect:CGRect(x:72,y:-94,width:140,height:73),cornerRadius:5)
            panel.stroke(display,with:.color(Cabin.ink),lineWidth:12)
            panel.stroke(display,with:.linearGradient(Gradient(colors:[Cabin.rim,Cabin.slate,
                                                                       .black,Cabin.rim]),
                                                       startPoint:CGPoint(x:72,y:-93),
                                                       endPoint:CGPoint(x:79,y:-21)),lineWidth:8)
            panel.stroke(display,with:.color(.black),lineWidth:3.5)
            panel.fill(display,with:.linearGradient(Gradient(colors:[Cabin.screen,Cabin.ink,.black]),
                                                     startPoint:CGPoint(x:103,y:-94),
                                                     endPoint:CGPoint(x:120,y:-21)))
            let glint = Cabin.polygon([(78,-92),(177,-92),(133,-64),(74,-60),(74,-86)])
            panel.fill(glint,with:.color(.white.opacity(0.048)))
            panel.knob(x:247,y:-57,radius:15,angle:-0.52)
            panel.fastener(236,-94)
            panel.fastener(266,-16)
            panel.fastener(67,-10)
            // Key recesses and their small metal caps are part of the static shell.
            var keys = Path()
            for index in 0..<6 {
                let x = CGFloat(index)*21+81
                keys.addRoundedRect(in:CGRect(x:x,y:-14,width:14,height:7),
                                    cornerSize:CGSize(width:1.5,height:1.5))
            }
            panel.stroke(keys,with:.color(.black),lineWidth:2)
            panel.metal(keys,from:-14,to:-7)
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
        let colors = [Cabin.rim,Cabin.slate,Cabin.ink,Cabin.slate,Cabin.ink]
        fill(path,with:.linearGradient(Gradient(colors:colors),startPoint:CGPoint(x:0,y:from),
                                       endPoint:CGPoint(x:0,y:to)))
    }

    func fastener(_ x:CGFloat, _ y:CGFloat) {
        let head = Path(ellipseIn:CGRect(x:x-3.6,y:y-3.6,width:7.2,height:7.2))
        stroke(head,with:.color(.black),lineWidth:2.7)
        fill(head,with:.linearGradient(Gradient(colors:[Cabin.silver,Cabin.rim,Cabin.slate]),
                                       startPoint:CGPoint(x:x-1,y:y-3),endPoint:CGPoint(x:x+1,y:y+3)))
        var slot = Path()
        slot.segment(x-2,y+2,x+2,y-2)
        stroke(slot,with:.color(Cabin.ink),lineWidth:1.4)
    }

    func knob(x:CGFloat, y:CGFloat, radius r:CGFloat, angle:Double) {
        var dial = self
        dial.translateBy(x:x,y:y)
        let body = Path(ellipseIn:CGRect(x:-r,y:-r,width:r*2,height:r*2))
        dial.stroke(body,with:.color(.black),lineWidth:5)
        dial.metal(body,from:-r,to:r)
        var teeth = Path(), marks = Path()
        for i in 0..<36 {
            let theta = CGFloat(i) * .pi / 18
            let dx = sin(theta), dy = -cos(theta)
            teeth.segment((r-3)*dx,(r-3)*dy,r*dx,r*dy)
            if i.isMultiple(of:3) && (i<=12 || i>=24) {
                marks.segment((r+3)*dx,(r+3)*dy,(r+6)*dx,(r+6)*dy)
            }
        }
        dial.stroke(teeth,with:.color(Cabin.silver.opacity(0.5)),lineWidth:0.85)
        dial.stroke(marks,with:.color(Cabin.silver),lineWidth:1)
        let cap = Path(ellipseIn:CGRect(x:3-r,y:3-r,width:2*r-6,height:2*r-6))
        dial.stroke(cap,with:.color(Cabin.rim),lineWidth:1.6)
        dial.fill(cap,with:.linearGradient(Gradient(colors:[Cabin.slate,Cabin.ink]),
                                            startPoint:CGPoint(x:0,y:-r),endPoint:CGPoint(x:0,y:r)))
        dial.rotate(by:.radians(angle))
        var indicator = Path()
        indicator.segment(0,-r+2,0,-r+9)
        dial.stroke(indicator,with:.color(Cabin.amber),lineWidth:2.7)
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
