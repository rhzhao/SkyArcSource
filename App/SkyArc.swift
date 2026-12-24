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
                FlightView(game:game,active:game.phase == .flying,inside:game.cockpit,mode:game.mode,phase:game.phase,
                           conditions:game.conditions,region:game.region,inspecting:game.inspecting,orbit:game.orbit)
                    .ignoresSafeArea()
                if game.cockpit && !game.inspecting {
                    Cockpit(pose:game.hud.pose,grounded:game.hud.grounded).ignoresSafeArea()
                }
                if game.phase == .flying {
                    HUD(game:game)
                    PowerPanel(game:game,compact:compact)
                    #if os(iOS)
                    TouchPanel(game:game)
                    #endif
                } else if game.inspecting {
                    ModelView(game:game,small:compact)
                } else if !game.showAtlas {
                    LinearGradient(stops:[.init(color:ink.opacity(0.89),location:0),
                                          .init(color:ink.opacity(0.71),location:0.30),
                                          .init(color:ink.opacity(0),location:0.60)],
                                   startPoint:.leading,endPoint:.trailing)
                        .ignoresSafeArea()
                    menu(compact)
                    WeatherPanel(game:game,small:compact)
                        .padding(compact ? 12 : 26)
                        .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.bottomTrailing)
                }
                VStack {
                    HStack(spacing:10) {
                        Spacer()
                        if game.phase == .ready || game.phase == .paused {
                            action("rotate.3d","赏机",game.inspect)
                        }
                        if game.phase == .flying {
                            action("pause.fill", "暂停") { game.toggle() }
                        }
                        action(game.muted ? "speaker.slash.fill" : "speaker.wave.2.fill",
                               game.muted ? "开启声音" : "静音",game.mute)
                        action(game.cockpit ? "airplane" : "viewfinder", "切换视角") { game.cockpit.toggle() }
                    }
                    Spacer()
                }.padding(compact ? 12 : 24)
                    .opacity(game.showAtlas || game.inspecting ? 0 : 1)
                    .allowsHitTesting(!game.showAtlas && !game.inspecting)
                    .accessibilityHidden(game.showAtlas || game.inspecting)
                if game.showAtlas {
                    Atlas(pose:game.hud.pose,selectable:game.phase == .ready,
                          selected:game.mode == .explore ? game.region : 0,
                          choose:game.travel,close:game.map)
                    .background(ink.ignoresSafeArea())
                }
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
        let race = game.mode == .race
        let result = race ? "航线完成" : "降落完成"
        return VStack(alignment:.leading,spacing:small ? 8 : 15) {
            HStack(spacing:8) {
                ForEach(0..<3,id:\.self) { _ in
                    Rectangle().frame(width:5,height:14).rotationEffect(.degrees(25))
                }
                Text("BAY FIELD   /   07").tracking(2).padding(.leading,5)
            }.font(.system(size:11,weight:.bold,design:.monospaced)).foregroundStyle(lime)
            Text(ready ? "SKYARC" : end ? result : "已暂停")
                .font(.system(size:small ? 39 : 65,weight:.black,design:.rounded)).italic()
            if ready {
                VStack(alignment:.leading,spacing:6) {
                    HStack(spacing:6) { modeButton(.runway,small); modeButton(.landing,small) }
                    HStack(spacing:6) { modeButton(.explore,small); modeButton(.race,small) }
                }
                Text(game.mode == .explore ? "起点  /  " + Atlas.names[game.region] + "    ·    区域地图可换起点" : game.mode.note)
                    .font(.system(size:small ? 12 : 14,weight:.medium))
                    .frame(maxWidth:small ? 265 : 340,alignment:.leading)
                    .fixedSize(horizontal:false,vertical:true)
            } else {
                Text(String(format:"%@   /   %.1f 秒   ·   重试 %d 次",game.mode.title,game.hud.seconds,game.hud.retries))
                    .font(.system(size:small ? 14 : 17,weight:.semibold))
                if race { Briefing(game:game,compact:small) }
                if end && !race {
                    Label(String(format:"落点距中线 %.1f m",game.hud.landingOffset),
                          systemImage:game.hud.landingOffset <= 5 ? "star.fill" : "flag.checkered")
                        .foregroundStyle(lime)
                }
            }
            HStack(spacing:15) {
                Button(action:game.toggle) {
                    HStack(spacing:24) {
                        Text(ready ? "开始飞行" : end ? "再飞一次" : "继续飞行")
                        Image(systemName:"arrow.right")
                    }.font(.system(size:16,weight:.bold))
                        .padding(.horizontal,21).frame(height:small ? 43 : 50)
                        .foregroundStyle(ink).background(lime,in:Capsule())
                }
                if !ready {
                    Button(action:game.reset) {
                        Label("主菜单",systemImage:"house").font(.system(size:14,weight:.semibold))
                            .padding(.horizontal,14).frame(height:44).background(ink.opacity(0.58),in:Capsule())
                    }
                }
            }.padding(.vertical,small ? 2 : 6)
            #if os(macOS)
            Text("↑  低头    ↓  抬头    ← →  转向    W / S  油门    − / =  最小 / 最大\nU  收轮    J  放轮    A  自动    C  视角    M  静音    V  赏机\n空格  开始或暂停    R  主菜单    1 – 4  选择模式\nG  地图    Y  天气    T  时段    B  昼夜循环")
                .font(.system(size:13,weight:.medium)).lineSpacing(6)
            #else
            Text("上推低头 · 下拉抬头 · 右侧滑动调油门")
                .font(.system(size:12,weight:.medium))
            #endif
        }.shadow(color:.black.opacity(0.17),radius:3)
            .padding(.leading,small ? 18 : 54)
            .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.leading)
    }

    func modeButton(_ item: FlightMode, _ small: Bool) -> some View {
        let chosen = game.mode == item
        return Button { game.select(item) } label: {
            HStack(spacing:8) {
                Image(systemName:item.icon).foregroundStyle(chosen ? lime : .white)
                Text(item.title)
            }.font(.system(size:small ? 13 : 15, weight:.semibold))
                .frame(width:small ? 116 : 144,height:small ? 41 : 50)
                .background(chosen ? ink.opacity(0.84) : .white.opacity(0.12),in:RoundedRectangle(cornerRadius:11))
                .overlay(RoundedRectangle(cornerRadius:11).stroke(chosen ? lime : .white.opacity(0.21),lineWidth:1.3))
        }.accessibilityAddTraits(chosen ? .isSelected : [])
    }
}

struct WeatherPanel: View {
    @ObservedObject var game: Session
    let small: Bool

    var body: some View {
        VStack(alignment:.trailing,spacing:8) {
            Button(action:game.map) {
                HStack(spacing:9) {
                    Image(systemName:"map.fill").foregroundStyle(lime)
                    Text("区域地图")
                    Image(systemName:"chevron.right").font(.caption2)
                }.frame(height:42).padding(.horizontal,15)
                    .background(ink.opacity(0.78),in:Capsule())
            }
            HStack(spacing:0) {
                Button { game.conditions.nextWeather() } label: {
                    Label(game.conditions.weather.title,systemImage:game.conditions.weather.icon)
                        .frame(width:small ? 76 : 92,height:44).contentShape(Rectangle())
                }.accessibilityHint("切换天气")
                divider
                Button { game.conditions.nextTime(game.hud.seconds) } label: {
                    Text(game.conditions.formatted(game.hud.seconds)).monospacedDigit()
                        .frame(width:small ? 59 : 72,height:44).contentShape(Rectangle())
                }.accessibilityHint("切换时段")
                divider
                Button { game.conditions.toggleCycle(game.hud.seconds) } label: {
                    HStack(spacing:4) {
                        Image(systemName:game.conditions.cycling ? "arrow.triangle.2.circlepath" : "lock.fill")
                        Text(game.conditions.cycling ? "循环" : "固定")
                    }.foregroundStyle(game.conditions.cycling ? lime : .white)
                        .frame(width:small ? 67 : 79,height:44).contentShape(Rectangle())
                }.accessibilityHint("切换昼夜循环")
            }.background(ink.opacity(0.78),in:Capsule())
        }.font(.system(size:small ? 12 : 14,weight:.semibold))
    }
    var divider: some View { Rectangle().fill(.white.opacity(0.28)).frame(width:1,height:15) }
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

    private var status: String {
        let s = game.hud
        if s.seconds - game.retryAt < 1.7 {
            switch Int(s.lastFault) {
            case MissedRing: return "漏环  ·  返回检查点"
            case MapLimit: return "飞出海湾  ·  已重置"
            case CityContact: return "碰到建筑  ·  重新出发"
            case GearNotDown: return "起落架未放下  ·  重新进场"
            case MissedRunway: return "未落稳  ·  重新进场"
            default: return "触地  ·  重新出发"
            }
        }
        let p = s.pose
        if game.mode != .race && min(Float(WorldHalfX)-abs(p.x),p.z-Float(WorldMinZ),Float(WorldMaxZ)-p.z)<1400 {
            return "接近边界"
        }
        switch Int(s.stage) {
        case Rolling: return game.thrustPercent == 0 ? "油门为零  ·  加油门起飞" : "跑道滑行  ·  辅助起飞"
        case Climbing: return "自动爬升"
        case Braking: return "已接地  ·  自动减速"
        case Approach: return String(format:"进场  ·  距中线 %.0f m",abs(s.pose.x))
        default: return "自由飞行"
        }
    }

    var body: some View {
        let s = game.hud, p = s.pose
        let g = s.target
        let race = game.mode == .race
        let range = hypot(hypot(g.x-p.x,g.z-p.z),g.y-p.y)
        let angle = race ? atan2(g.x-p.x,g.z-p.z) : atan2(-p.x,-1200-p.z)
        let turn = angle-p.heading
        return GeometryReader { proxy in
            let compact = proxy.size.height < 540
            ZStack(alignment:.top) {
                HStack(spacing:9) {
                    if race && s.seconds-game.retryAt > 1.7 {
                        Text(String(format:"RING %02d / 08",s.passed+1)).foregroundStyle(lime)
                        Text(String(format:"%04d M",Int(range)))
                        Image(systemName:"location.north.fill").rotationEffect(.radians(Double(turn)))
                    } else {
                        Text(status).foregroundStyle(lime)
                        if !race && s.stage == Airborne {
                            Image(systemName:"location.north.fill").rotationEffect(.radians(Double(turn)))
                            Text(String(format:"机场 %.1f km",hypot(p.x,p.z+1200)/1000))
                        }
                    }
                }.padding(.horizontal,13).frame(height:compact ? 36 : 41)
                    .background(ink.opacity(0.74),in:Capsule())
                HStack {
                    VStack(alignment:.leading,spacing:3) {
                        HStack(spacing:5) {
                            Image(systemName:game.conditions.weather == .clear && game.conditions.light(s.seconds).w < 0.4 ? "moon.stars.fill" : game.conditions.weather.icon).foregroundStyle(lime)
                            Text(game.conditions.formatted(s.seconds))
                        }
                        Text(String(format:"%.1f S",s.seconds)).font(.caption2)
                        Text(game.fps == 0 ? "— FPS" : "\(game.fps) FPS").font(.caption2).opacity(0.9)
                    }.padding(.horizontal,10).frame(height:60)
                        .background(ink.opacity(0.56),in:RoundedRectangle(cornerRadius:12))
                    Spacer()
                }
                if !game.cockpit {
                    HStack {
                        metric("SPD",Int(p.speed*3.6),"km/h")
                        Spacer()
                        metric("ALT",Int(p.y),"m")
                    }.frame(maxHeight:.infinity).offset(y:compact ? -18 : 0)
                }
            }.padding(compact ? 14 : 26)
                .font(.system(size:compact ? 12 : 15,weight:.bold,design:.monospaced))
                .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.top)
        }.allowsHitTesting(false)
    }
    func metric(_ label:String, _ value:Int, _ unit:String) -> some View {
        VStack(spacing:2) {
            Text(label).foregroundStyle(lime)
            Text(verbatim:String(value)).font(.system(size:22,weight:.bold,design:.monospaced))
                .lineLimit(1).minimumScaleFactor(0.72)
            Text(unit).font(.caption2)
        }.frame(width:65,height:70).background(ink.opacity(0.55),in:RoundedRectangle(cornerRadius:12))
    }
}

struct PowerPanel: View {
    @ObservedObject var game: Session
    let compact: Bool

    private var label: String {
        if game.hud.grounded { return "地面锁定" }
        if game.hud.gear < 0.001 { return "已收起" }
        if game.hud.gear > 0.999 { return "已放下" }
        return "伸出 \(Int(game.hud.gear*100))%"
    }

    private func command(_ title: String,_ value: Int) -> some View {
        let active = game.hud.gearMode == Int32(value)
        return Button { game.gear(value) } label: {
            Text(title).frame(width:compact ? 44 : 56,height:44)
                .foregroundStyle(active ? ink : .white)
                .background(active ? lime : .white.opacity(0.095),in:RoundedRectangle(cornerRadius:10))
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(game.hud.grounded && value == GearUp)
        .opacity(game.hud.grounded && value == GearUp ? 0.44 : 1)
        .accessibilityAddTraits(active ? .isSelected : [])
    }

    private var power: some View {
        VStack(alignment:.leading,spacing:4) {
            Text("油门  \(game.thrustPercent)%").foregroundStyle(lime)
            GeometryReader { bar in
                Capsule().fill(.white.opacity(0.24))
                    .overlay(alignment:.leading) {
                        Capsule().fill(lime).frame(width:bar.size.width*CGFloat(game.thrustPercent)/100)
                    }
            }.frame(height:4)
        }.frame(width:compact ? 68 : 88).padding(.horizontal,6)
    }

    private var gearState: some View {
        VStack(spacing:3) {
            Text("起落架").foregroundStyle(.white.opacity(0.8))
            Text(label).lineLimit(1).minimumScaleFactor(0.76)
        }.frame(width:compact ? 56 : 76)
    }

    private var commands: some View {
        HStack(spacing:compact ? 5 : 7) {
            command("收轮",GearUp)
            command("放轮",GearDown)
            command("自动",GearAuto)
        }
    }

    var body: some View {
        Group {
            if game.cockpit {
                VStack(spacing:6) {
                    HStack(spacing:6) { power; gearState }
                    commands
                }
            } else {
                HStack(spacing:compact ? 5 : 7) { power; gearState; commands }
            }
        }
        .font(.system(size:compact ? 12 : 14,weight:.semibold,design:.rounded))
        .monospacedDigit()
        .padding(5).background(ink.opacity(0.82),in:RoundedRectangle(cornerRadius:15))
        .padding(.top,game.cockpit ? (compact ? 66 : 82) : 0)
        .padding(.trailing,game.cockpit ? (compact ? 12 : 24) : 0)
        .padding(.bottom,game.cockpit ? 0 : (compact ? 10 : 23))
        .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:game.cockpit ? .topTrailing : .bottom)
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
                        game.stick = SIMD2(Float(delta.width/36),Float(delta.height/36))
                    }.onEnded { _ in delta = .zero; game.stick = .zero })
                Spacer()
                VStack {
                    Image(systemName:"plus")
                    Capsule().fill(.white.opacity(0.28)).frame(width:2)
                    Image(systemName:"minus")
                }.padding(.vertical,12).frame(width:55,height:126)
                    .background(ink.opacity(0.48),in:Capsule())
                    .overlay(Capsule().fill(lime).frame(width:39,height:7)
                        .offset(y:-CGFloat(game.throttle)*39))
                    .contentShape(Capsule())
                    .gesture(DragGesture(minimumDistance:0).onChanged { e in
                        game.setPower(Float(63-e.location.y)/39)
                    })
            }
        }.padding(.horizontal,24).padding(.bottom,14)
    }
}
#endif

private struct ModelView: View {
    @ObservedObject var game: Session
    let small: Bool
    @State private var origin: V3?
    @State private var zoom: Float?

    var body: some View {
        ZStack {
            Color.clear.contentShape(Rectangle())
                .gesture(DragGesture(minimumDistance:4).onChanged { e in
                    let start = origin ?? game.orbit
                    origin = start
                    game.orbit.x = start.x-Float(e.translation.width)*0.008
                    game.orbit.y = min(1.5,max(-0.6,start.y+Float(e.translation.height)*0.006))
                }.onEnded { _ in origin = nil })
                .simultaneousGesture(MagnificationGesture().onChanged { amount in
                    let d = zoom ?? game.orbit.z
                    zoom = d
                    game.orbit.z = min(52,max(12,d/Float(amount)))
                }.onEnded { _ in zoom = nil })
                .onTapGesture { game.cleanView.toggle() }
                .ignoresSafeArea()
            if !game.cleanView {
                VStack {
                    HStack {
                        Button(action:game.inspect) { Label("返回",systemImage:"chevron.left") }
                        Spacer()
                        Button { game.conditions.nextWeather() } label: {
                            Label(game.conditions.weather.title,systemImage:game.conditions.weather.icon)
                        }
                        Divider().frame(height:16)
                        Button { game.conditions.nextTime(game.hud.seconds) } label: {
                            Label(game.conditions.formatted(game.hud.seconds),systemImage:"clock")
                        }
                    }.padding(.horizontal,17).frame(height:44).background(ink.opacity(0.75),in:Capsule())
                    Spacer()
                    HStack(spacing:0) {
                        Button { game.orbit.z = min(52,game.orbit.z+2) } label: {
                            Image(systemName:"minus.magnifyingglass").frame(width:48,height:44)
                        }.accessibilityLabel("缩小")
                        Text("拖动旋转  ·  点画面隐藏或显示工具栏")
                        Button { game.orbit.z = max(12,game.orbit.z-2) } label: {
                            Image(systemName:"plus.magnifyingglass").frame(width:48,height:44)
                        }.accessibilityLabel("放大")
                    }.background(ink.opacity(0.75),in:Capsule())
                }.font(.system(size:small ? 12 : 14,weight:.semibold))
                    .padding(small ? 10 : 24)
            }
        }
    }
}
