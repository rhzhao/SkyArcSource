import SwiftUI

@main
struct SkyArc: App {
    var body: some Scene {
        WindowGroup {
            FlightDeck()
            #if os(macOS)
                .frame(minWidth:800,minHeight:480)
            #endif
        }
        #if os(macOS)
        .defaultSize(width:1180,height:710)
        #endif
    }
}

private let ink = Color(red:0.025,green:0.083,blue:0.14)
private let lime = Color(red:0.82,green:1,blue:0.37)

struct FlightDeck: View {
    @StateObject private var game = Session()
    @Environment(\.scenePhase) var visibility

    var body: some View {
        GeometryReader { proxy in
            let compact = proxy.size.height < 540
            ZStack {
                FlightView(game:game,active:game.phase == .flying,inside:game.cockpit)
                    .ignoresSafeArea()
                if game.cockpit { Canopy().ignoresSafeArea().allowsHitTesting(false) }
                if game.phase == .flying {
                    HUD(game:game)
                    #if os(iOS)
                    TouchPanel(game:game)
                    #endif
                } else {
                    LinearGradient(stops:[.init(color:ink.opacity(0.89),location:0),
                                          .init(color:ink.opacity(0.63),location:0.27),
                                          .init(color:ink.opacity(0),location:0.57)],
                                   startPoint:.leading,endPoint:.trailing)
                        .ignoresSafeArea()
                    menu(compact)
                }
                VStack {
                    HStack(spacing:10) {
                        Spacer()
                        if game.phase == .flying {
                            action("pause.fill", "暂停") { game.toggle() }
                        }
                        action(game.cockpit ? "airplane" : "viewfinder", "切换视角") { game.cockpit.toggle() }
                    }
                    Spacer()
                }.padding(compact ? 12 : 24)
                if let error = game.problem {
                    Text("Metal 启动失败\n" + error).padding().background(ink)
                }
            }
            .foregroundStyle(.white)
            .buttonStyle(.plain)
        }
        .background(ink)
        .onChange(of:visibility) { phase in
            if phase != .active && game.phase == .flying { game.toggle() }
        }
        #if os(iOS)
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        #endif
    }

    func action(_ icon:String, _ title:String, _ handler:@escaping ()->Void) -> some View {
        Button(action:handler) {
            Image(systemName:icon).font(.system(size:17,weight:.semibold))
                .frame(width:44,height:44).background(ink.opacity(0.57),in:Circle())
        }.accessibilityLabel(title)
    }

    func menu(_ small:Bool) -> some View {
        let end = game.phase == .finished
        let ready = game.phase == .ready
        return VStack(alignment:.leading,spacing:small ? 7 : 15) {
            HStack(spacing:9) {
                ForEach(0..<3,id:\.self) { _ in
                    Rectangle().frame(width:5,height:15).rotationEffect(.degrees(25))
                }
                Text("FLIGHT  /  01").tracking(2).padding(.leading,5)
            }.font(.system(size:12,weight:.bold,design:.monospaced)).foregroundStyle(lime)
            Text(ready ? "SKYARC" : end ? "航线完成" : "已暂停")
                .font(.system(size:small ? 44 : 68,weight:.black,design:.rounded)).italic()
            Text(end ? String(format:"用时 %.1f 秒   ·   重试 %d 次",game.hud.seconds,game.hud.retries) :
                 "雾湾航线   /   穿越 8 道光环")
                .font(.system(size:small ? 15 : 19,weight:.semibold))
            Briefing(game:game,compact:small)
            HStack(spacing:16) {
                Button(action:game.toggle) {
                    HStack(spacing:25) {
                        Text(ready ? "开始飞行" : end ? "再飞一次" : "继续飞行")
                        Image(systemName:"arrow.right")
                    }.font(.system(size:16,weight:.bold))
                        .padding(.horizontal,22).frame(height:48)
                        .foregroundStyle(ink).background(lime,in:Capsule())
                }
                if !ready { action("arrow.counterclockwise","重置航线",game.reset) }
            }.padding(.vertical,small ? 4 : 10)
            #if os(macOS)
            Text("↑ ↓  俯仰     ← →  转弯     W / S  变速\n空格  开始或暂停     C  视角     R  重置")
                .font(.system(size:13,weight:.medium)).lineSpacing(6)
            #else
            Text("左手控制方向和俯仰   ·   右手调速")
                .font(.system(size:12,weight:.medium))
            #endif
        }.shadow(color:.black.opacity(0.19),radius:4)
            .padding(.leading,small ? 22 : 58)
            .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.leading)
    }
}

struct Briefing: View {
    @ObservedObject var game: Session
    let compact: Bool
    var body: some View {
        VStack(alignment:.leading,spacing:6) {
            Canvas { ctx,size in
                let n = Int32(RouteLength)
                var line = Path()
                for i in 0..<n {
                    let gate = routeGate(i)
                    let point = CGPoint(x:6+CGFloat(gate.z-740)/4900*(size.width-12),
                                        y:size.height/2+CGFloat(gate.x)/480*(size.height-9))
                    if i == 0 { line.move(to:point) } else { line.addLine(to:point) }
                    let r: CGFloat = i == game.hud.passed ? 5 : 3
                    let dot = Path(ellipseIn:CGRect(x:point.x-r,y:point.y-r,width:r*2,height:r*2))
                    ctx.fill(dot,with:.color(i <= game.hud.passed ? lime : .white))
                }
                ctx.stroke(line,with:.color(.white.opacity(0.72)),lineWidth:1.3)
            }.frame(width:compact ? 198 : 265,height:compact ? 30 : 48)
            HStack(spacing:10) {
                Label("零重试",systemImage:game.hud.retries > 0 ? "xmark.circle" :
                        game.phase == .finished ? "checkmark.seal.fill" : "star")
                    .foregroundStyle(game.hud.retries > 0 ? .white : lime)
                if game.best > 0 {
                    Text(String(format:"最佳  %.1f 秒",game.best))
                } else { Text("奖励目标") }
            }.font(.system(size:compact ? 12 : 14,weight:.medium))
        }
    }
}

struct HUD: View {
    @ObservedObject var game: Session
    var body: some View {
        let s = game.hud, p = s.pose
        let g = s.target
        let range = hypot(hypot(g.x-p.x,g.z-p.z),g.y-p.y)
        let angle = atan2(g.x-p.x,g.z-p.z)-p.heading
        let turn = atan2(sin(angle),cos(angle))
        return GeometryReader { proxy in
            let compact = proxy.size.height < 540
            VStack(spacing:0) {
                HStack(spacing:10) {
                    Text(String(format:"RING  %02d / 08",s.passed+1)).foregroundStyle(lime)
                    Text(String(format:"%04d M",Int(range)))
                    Image(systemName:"location.north.fill").rotationEffect(.radians(Double(turn)))
                }.padding(.horizontal,16).frame(height:40).background(ink.opacity(0.63),in:Capsule())
                HStack(spacing:5) {
                    ForEach(0..<Int(RouteLength),id:\.self) { i in
                        Capsule().fill(i < s.passed ? lime : Color.white.opacity(0.55)).frame(width:19,height:3)
                    }
                }.padding(.top,8)
                Spacer()
                HStack {
                    metric("SPD",Int(p.speed*3.6),"km/h")
                    Spacer()
                    metric("ALT",Int(p.y),"m")
                }
                Spacer()
                VStack(spacing:5) {
                    Text(String(format:"%.1f S   /   重试 %d",s.seconds,s.retries))
                    Text(game.fps == 0 ? "— FPS" : "\(game.fps) FPS").font(.caption2).opacity(0.85)
                }.padding(10).background(ink.opacity(0.52),in:RoundedRectangle(cornerRadius:12))
            }.padding(compact ? 14 : 26)
                .font(.system(size:compact ? 12 : 15,weight:.bold,design:.monospaced))
                .frame(maxWidth:.infinity)
        }.allowsHitTesting(false)
    }
    func metric(_ label:String, _ value:Int, _ unit:String) -> some View {
        VStack(spacing:2) {
            Text(label).foregroundStyle(lime)
            Text("\(value)").font(.system(size:22,weight:.bold,design:.monospaced))
            Text(unit).font(.caption2)
        }.frame(width:65,height:70).background(ink.opacity(0.55),in:RoundedRectangle(cornerRadius:12))
    }
}

struct Canopy: View {
    var body: some View {
        Canvas { ctx,size in
            let w = size.width, h = size.height
            var arch = Path()
            arch.move(to:CGPoint(x:0,y:h))
            arch.addLine(to:CGPoint(x:w*0.26,y:h*0.84))
            arch.addLine(to:CGPoint(x:w*0.74,y:h*0.84))
            arch.addLine(to:CGPoint(x:w,y:h))
            ctx.fill(arch,with:.color(ink))
            ctx.stroke(arch,with:.color(.gray),lineWidth:4)
            for i in -5...5 {
                let x = w/2+CGFloat(i)*w*0.033
                var tick = Path()
                tick.move(to:CGPoint(x:x,y:h*0.86))
                tick.addLine(to:CGPoint(x:x,y:h*0.86+(i%5==0 ? 10 : 5)))
                ctx.stroke(tick,with:.color(lime),lineWidth:2)
            }
            var guide = Path()
            guide.move(to:CGPoint(x:w/2-28,y:h/2))
            for (x,y) in [(-9,0),(0,6),(9,0),(28,0)] {
                guide.addLine(to:CGPoint(x:w/2+CGFloat(x),y:h/2+CGFloat(y)))
            }
            ctx.stroke(guide,with:.color(ink.opacity(0.52)),lineWidth:4)
            ctx.stroke(guide,with:.color(lime),lineWidth:2)
        }
    }
}

#if os(iOS)
struct TouchPanel: View {
    @ObservedObject var game: Session
    @State private var delta = CGSize.zero
    var body: some View {
        VStack {
            Spacer()
            HStack(alignment:.bottom) {
                ZStack {
                    Circle().fill(ink.opacity(0.35))
                    Circle().stroke(.white.opacity(0.48),lineWidth:1)
                    Image(systemName:"arrow.up.and.down.and.arrow.left.and.right").opacity(0.68)
                    Circle().fill(.white.opacity(0.75)).frame(width:39).offset(delta)
                }.frame(width:112,height:112).contentShape(Circle())
                    .gesture(DragGesture(minimumDistance:0).onChanged { event in
                        let x = event.location.x-56, y = event.location.y-56
                        let factor = 36/max(36,hypot(x,y))
                        delta = CGSize(width:x*factor,height:y*factor)
                        game.stick = SIMD2(Float(delta.width/36),Float(-delta.height/36))
                    }.onEnded { _ in delta = .zero; game.stick = .zero })
                Spacer()
                VStack {
                    Image(systemName:"plus")
                    Spacer()
                    Image(systemName:"minus")
                }.padding(.vertical,12).frame(width:55,height:126)
                    .background(ink.opacity(0.48),in:Capsule())
                    .overlay(Capsule().fill(lime).frame(width:39,height:7)
                        .offset(y:-CGFloat(game.throttle)*39))
                    .contentShape(Capsule())
                    .gesture(DragGesture(minimumDistance:0).onChanged { e in
                        game.throttle = max(-1,min(1,Float(63-e.location.y)/39))
                    })
            }
        }.padding(.horizontal,24).padding(.bottom,14)
    }
}
#endif
