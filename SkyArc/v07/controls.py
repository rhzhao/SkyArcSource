from pathlib import Path
p=Path('App/Engine.swift')
s=p.read_text().replace('    @Published var throttle: Float = 0','''    // Normalized stick value -1...1 corresponds to the UI's 0...100%.
    @Published private(set) var throttle: Float = 0
    var thrustPercent: Int { Int(((1+throttle)*50).rounded()) }
    func setPower(_ x: Float) {
        guard phase == .flying, x.isFinite else { return }
        let value = max(-1,min(1,x))
        if throttle != value { throttle = value }
    }
    func gear(_ command: Int) {
        guard phase == .flying else { return }
        flightSetGear(flight,Int32(command))
        hud = flightUpdate(flight,Stick(),0)
    }

    func press(_ code: UInt16) {
        guard phase == .flying else { return }
        switch code {
        case 32: gear(GearUp)
        case 38: gear(GearDown)
        case 0: gear(GearAuto)
        case 24: setPower(1)
        case 27: setPower(-1)
        case 13,1,123...126:
            if keys.insert(code).inserted && (code == 13 || code == 1) {
                setPower(throttle + (code == 13 ? 0.04 : -0.04))
            }
        default: break
        }
    }''')
s=s.replace('''        let input = Stick(roll: stick.x + held(124)-held(123),
                          pitch: stick.y + held(126)-held(125),
                          throttle: throttle + held(13)-held(1))''','''        let powerChange = held(13)-held(1)
        if powerChange != 0 {
            setPower(throttle + powerChange*Float(min(1.0/15,max(0,elapsed)))*0.84)
        }
        let input = Stick(roll: stick.x + held(124)-held(123),
                          pitch: stick.y + held(125)-held(126),
                          throttle: throttle)''')
p.write_text(s)
p=Path('App/Platform.swift')
s=p.read_text().replace('case 13,1,123...126: session?.keys.insert(event.keyCode)','case 0,1,13,24,27,32,38,123...126: session?.press(event.keyCode)')
p.write_text(s)
p=Path('App/SkyArc.swift')
s=p.read_text().replace('HUD(game:game)','HUD(game:game)\n                    PowerPanel(game:game,compact:compact)').replace('FIELD   /   06','FIELD   /   07').replace('["雾湾机场","雪岭","翡翠群岛","赤岩峡谷"][game.region]','Atlas.names[game.region]')
s=s.replace('方向键  飞行    W / S  变速    C  视角    M  静音\\n空格  开始或暂停    R  主菜单    1 – 4  选择模式\\nG  地图    Y  天气    T  时段    B  昼夜循环    V  赏机','''↑  低头    ↓  抬头    ← →  转向    W / S  油门    − / =  最小 / 最大\\nU  收轮    J  放轮    A  自动    C  视角    M  静音    V  赏机\\n空格  开始或暂停    R  主菜单    1 – 4  选择模式\\nG  地图    Y  天气    T  时段    B  昼夜循环''').replace('左手控制方向和俯仰   ·   右手调速','上推低头 · 下拉抬头 · 右侧滑动调油门')
s=s.replace('case MissedRunway:','case GearNotDown: return "起落架未放下  ·  重新进场"\n            case MissedRunway:')
s=s.replace('case Rolling: return "跑道滑行  ·  辅助起飞"','case Rolling: return game.thrustPercent == 0 ? "油门为零  ·  加油门起飞" : "跑道滑行  ·  辅助起飞"')
s=s.replace('Float(-delta.height/36)','Float(delta.height/36)').replace('game.throttle = max(-1,min(1,Float(63-e.location.y)/39))','game.setPower(Float(63-e.location.y)/39)').replace('''                    Image(systemName:"plus")
                    Spacer()
                    Image(systemName:"minus")''','''                    Image(systemName:"plus")
                    Capsule().fill(.white.opacity(0.28)).frame(width:2)
                    Image(systemName:"minus")''')
panel='''struct PowerPanel: View {
    @ObservedObject var game: Session
    let compact: Bool

    private var label: String {
        if game.hud.grounded { return "地面锁定" }
        if game.hud.gear < 0.001 { return "已收起" }
        if game.hud.gear > 0.999 { return "已放下" }
        return "伸出 \\(Int(game.hud.gear*100))%"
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

    var body: some View {
        HStack(spacing:compact ? 5 : 7) {
            VStack(alignment:.leading,spacing:4) {
                Text("油门  \\(game.thrustPercent)%").foregroundStyle(lime)
                GeometryReader { bar in
                    Capsule().fill(.white.opacity(0.24))
                        .overlay(alignment:.leading) {
                            Capsule().fill(lime).frame(width:bar.size.width*CGFloat(game.thrustPercent)/100)
                        }
                }.frame(height:4)
            }.frame(width:compact ? 68 : 88).padding(.horizontal,6)
            VStack(spacing:3) {
                Text("起落架").foregroundStyle(.white.opacity(0.68))
                Text(label).lineLimit(1).minimumScaleFactor(0.76)
            }.frame(width:compact ? 56 : 76)
            command("收轮",GearUp)
            command("放轮",GearDown)
            command("自动",GearAuto)
        }
        .font(.system(size:compact ? 12 : 14,weight:.semibold,design:.rounded))
        .monospacedDigit()
        .padding(5).background(ink.opacity(0.82),in:RoundedRectangle(cornerRadius:15))
        .padding(.bottom,compact ? 12 : 23)
        .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.bottom)
    }
}

'''
s=s.replace('#if os(iOS)\nstruct TouchPanel:',panel+'#if os(iOS)\nstruct TouchPanel:')
p.write_text(s)
p=Path('App/Atlas.swift')
s=p.read_text().replace('private let names = ["雾湾机场", "雪岭", "翡翠群岛", "赤岩峡谷"]','static let names = ["雾湾机场", "雪岭", "翡翠群岛", "赤岩峡谷", "港湾新城", "林海低空"]')
s=s.replace('names.indices','Self.names.indices').replace('names[i]','Self.names[i]').replace('edge < 350 ? 5 : 10','edge < 420 ? 5 : 9').replace('if edge >= 320','if edge >= 385').replace('edge > 415','edge > 470')
s=s.replace('labelPoint(point,here:here,large:large,width:width)','labelPoint(i,point,here:here,large:large,width:width)').replace('labelPoint(mark,here:here,large:large,width:width)','labelPoint(i,mark,here:here,large:large,width:width)').replace('func labelPoint(_ point:','func labelPoint(_ i: Int,_ point:')
s=s.replace('''        let side = point.x''','''        // The airport and port departures are less than 1.2 km apart.
        if i==0 { return CGPoint(x:point.x-diff,y:point.y+diff*0.65) }
        if i==4 { return CGPoint(x:point.x+diff,y:point.y-diff*0.48) }
        if i==5 { return CGPoint(x:point.x-diff,y:point.y-diff*0.55) }
        let side = point.x''')
s=s.replace('                let p = (row*width+col)*4','''                if (630...1610).contains(x) && (-1760...320).contains(z) {
                    color = (row+col)%3 == 0 ? RGB(162,173,187) : RGB(86,109,132)
                }
                if abs(x)<290 && (-2320...(-85)).contains(z) {
                    color = abs(x)<35 ? RGB(248,226,163) : RGB(92,112,119)
                }
                let p = (row*width+col)*4''')
p.write_text(s)
p=Path('Game.xcconfig')
p.write_text(p.read_text().replace('VERSION = 0.6','VERSION = 0.7').replace('VERSION = 6','VERSION = 7'))
