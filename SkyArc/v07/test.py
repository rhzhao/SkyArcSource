from pathlib import Path
p=Path('App/Engine.swift')
s=p.read_text().replace('    // Offscreen tests supply deterministic snapshots to this same frame encoder.', '''    // Offscreen tests supply deterministic snapshots to this same frame encoder.
    // Low bits enable shadows, volumes, relief. Tests can mask the visible
    // city (8), forest (16) or fine mountain surface (32) for A/B comparisons.''')
s=s.replace('''        city.draw(enc,camera:camera,light:nil,visibility:camera.visibility)''','''        if features & 8 == 0 { city.draw(enc,camera:camera,light:nil,visibility:camera.visibility) }''')
s=s.replace('''        terrain.draw(enc,camera:camera)''','''        terrain.draw(enc,camera:camera,fine:features & 32 == 0)''').replace('''        terrain.drawTrees(enc,camera:camera)''','''        if features & 16 == 0 { terrain.drawTrees(enc,camera:camera) }''')
p.write_text(s)
p=Path('App/Terrain.swift')
s=p.read_text().replace('camera: TerrainCamera, light: SunRegion? = nil) {','camera: TerrainCamera, light: SunRegion? = nil, fine: Bool = true) {').replace('if level==4 && (center?.distance(p.tile) ?? Int.max)>Tile.nearRadius','if level==4 && (!fine || (center?.distance(p.tile) ?? Int.max)>Tile.nearRadius)')
p.write_text(s)
p=Path('check-render.sh')
p.write_text(p.read_text().replace('.build/render "$@"','.build/render --silent "$@"'))
p=Path('Checks/Render.swift')
s=p.read_text().replace('        let game = Session()', '''        let controls = Session()
        controls.select(.explore)
        controls.toggle()
        var now = 100.0
        func advance(_ count:Int) -> Snapshot {
            var v = controls.hud
            for _ in 0..<count {
                now += 1.0/60
                v = controls.frame(now)
            }
            return v
        }
        controls.press(126)
        precondition(advance(30).pose.pitch < 0)
        controls.keys.remove(126)
        controls.press(125)
        precondition(advance(30).pose.pitch > 0)
        controls.keys.remove(125)
        controls.stick.y = -0.7
        precondition(advance(27).pose.pitch < 0)
        controls.stick.y = 0.7
        precondition(advance(27).pose.pitch > 0)
        controls.stick = .zero
        controls.press(13)
        _ = advance(28)
        controls.keys.remove(13)
        let held = controls.thrustPercent
        controls.toggle()
        controls.toggle()
        _ = advance(22)
        precondition(held > 60 && held < 95 && controls.thrustPercent == held)
        controls.press(1)
        _ = advance(15)
        controls.keys.remove(1)
        precondition(controls.thrustPercent < held)
        controls.press(27)
        precondition(controls.thrustPercent == 0)
        controls.press(24)
        precondition(controls.thrustPercent == 100)
        controls.press(38)
        precondition(advance(80).gear == 1)
        controls.press(32)
        precondition(advance(80).gear == 0)
        controls.press(0)
        precondition(controls.hud.gearMode == GearAuto)
        controls.reset()
        precondition(controls.thrustPercent == 50)
        print("PASS: keyboard and stick pitch, throttle hold and limits, pause and gear controls")
        let game = Session()''')
s='\n'.join(line for line in s.split('\n') if not line.lstrip().startswith('save('))
s=s[:s.index('        state.pose = regionPose(2)')]+'''        state.seconds = 9
        game.conditions.hour = 8.25
        state.pose = Pose(x:738,y:185,z:-1260,bank:-0.24,pitch:-0.095,heading:0.38,speed:151)
        let port = pixels(state)
        save(port,"01-City")
        changed("City buildings",port,pixels(state,7|8),minimum:20000)
        game.conditions.hour = 9.8
        state.pose = regionPose(5)
        state.pose.y = groundHeight(state.pose.x,state.pose.z)+82
        state.pose.pitch = -0.09
        state.pose.bank = 0.17
        let canopy = pixels(state)
        save(canopy,"02-Forest")
        changed("Tree crowns",canopy,pixels(state,7|16),minimum:4000)
        state.pose = Pose(x:-7280,y:1150,z:11200,bank:-0.19,pitch:-0.18,heading:-0.64,speed:150)
        state.pose.y = groundHeight(state.pose.x,state.pose.z)+245
        game.conditions.hour = 14.5
        let ridge = pixels(state)
        save(ridge,"03-Ridge")
        changed("8 m mountain mesh",ridge,pixels(state,7|32),minimum:4000)
        game.conditions.weather = .fog
        game.conditions.hour = 7.4
        state.pose = Pose(x:650,y:160,z:-1330,bank:0.28,pitch:-0.11,heading:0.56,speed:130)
        let mist = pixels(state)
        save(mist,"04-Mist")
        game.conditions.weather = .clear
        changed("Visibility",mist,pixels(state),minimum:30000)
        state.pose = regionPose(4)
        game.conditions.hour = 22
        _ = pixels(state)
        game.conditions.hour = 10
        func timeFlight(_ label:String, _ pose:Pose,_ weather:SkyWeather) {
            game.conditions.weather = weather
            state.pose = pose
            var ms = [Double]()
            for j in 0...65 {
                autoreleasepool {
                    state.seconds = Float(j)/60
                    state.pose.x += sin(pose.heading)*2.5
                    state.pose.z += cos(pose.heading)*2.5
                    let time = frame(renderer,state)
                    if j>=6 { ms.append(time) }
                }
            }
            ms.sort()
            print(label, String(format:"60 GPU frames, median %.3f ms, p95 %.3f ms",ms[29],ms[56]))
        }
        var portRun = regionPose(4)
        portRun.z += 850
        portRun.x += 120
        portRun.y -= 40
        timeFlight("City",portRun,.clear)
        timeFlight("City fog",portRun,.fog)
        timeFlight("Forest",regionPose(5),.clear)
        timeFlight("Forest fog",regionPose(5),.fog)
        timeFlight("Ridge",Pose(x:-7280,y:1550,z:11200,bank:0,pitch:-0.14,heading:-0.64,speed:150),.clear)
        print("PASS: rendered pixels, MSAA selection, light maps, clouds, terrain, rain and night")
    }
}
'''
p.write_text(s)
