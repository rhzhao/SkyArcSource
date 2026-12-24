from pathlib import Path
p=Path("App/SkyArc.swift")
s=p.read_text().replace('inside:game.cockpit)','inside:game.cockpit,mode:game.mode,phase:game.phase)').replace('if game.cockpit { Canopy().ignoresSafeArea().allowsHitTesting(false) }','''if game.cockpit {
                    Cockpit(pose:game.hud.pose,grounded:game.hud.grounded).ignoresSafeArea()
                }''').replace('                        action(game.cockpit','''                        action(game.muted ? "speaker.slash.fill" : "speaker.wave.2.fill",
                               game.muted ? "开启声音" : "静音",game.mute)
                        action(game.cockpit''').replace('ink.opacity(0.63),location:0.27','ink.opacity(0.71),location:0.30').replace('ink.opacity(0),location:0.57','ink.opacity(0),location:0.60')
a=s.index('    func menu(')
b=s.index('struct Briefing:')
s=s[:a]+'''    func menu(_ small:Bool) -> some View {
        let end = game.phase == .finished
        let ready = game.phase == .ready
        let race = game.mode == .race
        let result = race ? "航线完成" : "降落完成"
        return VStack(alignment:.leading,spacing:small ? 8 : 15) {
            HStack(spacing:8) {
                ForEach(0..<3,id:\\.self) { _ in
                    Rectangle().frame(width:5,height:14).rotationEffect(.degrees(25))
                }
                Text("BAY FIELD   /   03").tracking(2).padding(.leading,5)
            }.font(.system(size:11,weight:.bold,design:.monospaced)).foregroundStyle(lime)
            Text(ready ? "SKYARC" : end ? result : "已暂停")
                .font(.system(size:small ? 39 : 65,weight:.black,design:.rounded)).italic()
            if ready {
                VStack(alignment:.leading,spacing:6) {
                    HStack(spacing:6) { modeButton(.runway,small); modeButton(.landing,small) }
                    HStack(spacing:6) { modeButton(.explore,small); modeButton(.race,small) }
                }
                Text(game.mode.note)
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
            Text("方向键  飞行    W / S  变速    C  视角    M  静音\\n空格  开始或暂停    R  主菜单    1 – 4  选择模式")
                .font(.system(size:13,weight:.medium)).lineSpacing(6)
            #else
            Text("左手控制方向和俯仰   ·   右手调速")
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

''' + s[b:]
a=s.index('struct HUD:')
b=s.index('    func metric',a)
s=s[:a]+'''struct HUD: View {
    @ObservedObject var game: Session

    private var status: String {
        let s = game.hud
        if s.seconds - game.retryAt < 1.7 {
            switch Int(s.lastFault) {
            case MissedRing: return "漏环  ·  返回检查点"
            case MapLimit: return "飞出海湾  ·  已重置"
            case MissedRunway: return "未落稳  ·  重新进场"
            default: return "触地  ·  重新出发"
            }
        }
        switch Int(s.stage) {
        case Rolling: return "跑道滑行  ·  辅助起飞"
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
                        Text(String(format:"%.1f S",s.seconds))
                        Text(game.fps == 0 ? "— FPS" : "\\(game.fps) FPS").font(.caption2).opacity(0.9)
                    }.padding(.horizontal,12).frame(height:43)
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
''' + s[b:]
s=s[:s.index('struct Canopy:')] + s[s.index('#if os(iOS)\nstruct TouchPanel:'):]
p.write_text(s)
