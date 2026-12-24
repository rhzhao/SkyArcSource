from pathlib import Path
s=Path('platform/Apple/FlightLab/Departure.swift').read_text()
a=s.index('    if CommandLine.arguments.count == 3')
b=s.index('    withExtendedLifetime',a)
s=s[:a]+'''    DispatchQueue.main.asyncAfter(deadline: .now()+0.8) {
      let s = host.studio!
      let dir = URL(fileURLWithPath:"DIR")
      let a = try! s.decode(Data(contentsOf:dir.appendingPathComponent("Studio.json")))
      s.restore(a)
      precondition(s.regions.count == 16 && a.layer[3] == 292890)
      for keep in [true,false] {
        let before = s.current()
        s.clearPlans(keepingTerrain:keep)
        let data = try! JSONEncoder().encode(s.current())
        let out = try! s.decode(data)
        precondition(out.selected == a.selected && out.poly == a.poly)
        precondition(before.rotation == out.rotation && before.distance == out.distance && before.tilt == out.tilt)
        precondition(out.regions!.count == a.regions!.count)
        for (r,q) in zip(a.regions!,out.regions!) {
           precondition(r.id == q.id && r.name == q.name && r.polygonXZ == q.polygonXZ && q.requirements.isEmpty)
        }
        precondition(keep ? out.layer == a.layer : out.layer.count == 6)
        try! data.write(to:dir.appendingPathComponent(keep ? "保留圈选和地形.json" : "仅保留圈选.json"))
        s.clearPlans(keepingTerrain:keep)
        s.undo()
        precondition(s.d.layer == a.layer && s.regions.map{$0.requirements} == a.regions!.map{$0.requirements})
        print("file passed",keep,out.layer.count)
      }
      s.verifyLake()
      print("lake passed")
      s.verifyRoads()
      print("roads and links passed")
      host.editor?.performClose(nil)
      exit(0)
    }
'''.replace('DIR',str(Path('reports/world143/base').resolve()))+s[b:]
Path('.local/r143/Smoke.swift').write_text(s)
