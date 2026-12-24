import Cocoa
import SwiftUI
import SceneKit
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let s = Studio(frame: NSRect(x: 0, y: 0, width: 980, height: 800))
let w = NSWindow(
  contentRect: NSRect(x: 0, y: 0, width: 1370, height: 850),
  styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
w.title = "SkyArc Studio 06   /   群山与海湾"
w.contentView = NSHostingView(rootView: Panel(s: s))
w.center()
w.makeKeyAndOrderFront(nil)
w.acceptsMouseMovedEvents=true
s.resumeDraft()
app.activate(ignoringOtherApps: true)
if CommandLine.arguments.contains("--test") {
  DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
    if CommandLine.arguments.contains("--regions") {
      let file = Bundle.main.url(forResource: "Regions04", withExtension: "json")!
      let layer = try! s.decode(Data(contentsOf: file))
      s.restore(layer)
      precondition(s.regions.count == 5 && s.d.layer[3] == 0)
      for area in s.regions { s.choose(area.id) }
      s.focus(6256, -1312, 1900)
      let copy = try! s.decode(JSONEncoder().encode(s.current()))
      precondition(copy.regions?.count == 5 && s.renderingAPI == .metal)
      try! s.testFlight(["--studio-shot", URL(fileURLWithPath: "878-studio.png").path])
      s.process!.waitUntilExit()
      precondition(s.process!.terminationStatus == 0)
      print("STUDIO 04 METAL REGIONS AND FLIGHT PASSED")
      app.terminate(nil)
      return
    }
    let event = NSEvent.mouseEvent(
      with: .leftMouseDown,
      location: s.convert(NSPoint(x: s.bounds.midX, y: s.bounds.midY), to: nil), modifierFlags: [],
      timestamp: 0, windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1,
      pressure: 1)!
    precondition(s.pick(event) != nil)

    func snap(_ n: String) {
      RunLoop.current.run(until: Date().addingTimeInterval(0.32))
      let content = w.contentView!
      let rep = content.bitmapImageRepForCachingDisplay(in: content.bounds)!
      content.cacheDisplay(in: content.bounds, to: rep)
      let viewport = s.snapshot()
      let im = NSImage(size: content.bounds.size)
      im.lockFocus()
      NSImage(cgImage: rep.cgImage!, size: content.bounds.size).draw(in: content.bounds)
      viewport.draw(in: s.convert(s.bounds, to: content))
      im.unlockFocus()
      let png = NSBitmapImageRep(data: im.tiffRepresentation!)!.representation(
        using: .png, properties: [:])!
      try! png.write(to: URL(fileURLWithPath: n + ".png"))
    }
    func simulate(_ type:NSEvent.EventType, _ dx:CGFloat, _ dy:CGFloat, option:Bool=false,shift:Bool=false){
      let point=s.convert(CGPoint(x:s.bounds.midX+dx,y:s.bounds.midY+dy),to:nil)
      let e=NSEvent.mouseEvent(with:type, location:point,modifierFlags:option ? [.option]:(shift ? [.shift]:[]),timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:w.windowNumber,context:nil,eventNumber:1,clickCount:1,pressure:1)!
      w.sendEvent(e)
    }
    if CommandLine.arguments.contains("--buildings") {
      setbuf(stdout,nil)
      precondition(s.renderingAPI == .metal)
      let old = try! s.decode(Data(contentsOf:Bundle.main.url(forResource:"Regions04",withExtension:"json")!))
      precondition(old.regions?.count==5)
      s.restore(Draft())
      s.angle=0;s.elev=1.54;s.cameraPose()
      let start=s.target
      let cg=CGEvent(scrollWheelEvent2Source:nil,units:.pixel,wheelCount:2,wheel1:22,wheel2:13,wheel3:0)!
      cg.setIntegerValueField(.scrollWheelEventIsContinuous,value:1)
      let scroll=NSEvent(cgEvent:cg)!
      s.scrollWheel(with:scroll)
      print("scroll",scroll.scrollingDeltaX,scroll.scrollingDeltaY,s.target.x-start.x,s.target.z-start.z)
      precondition((s.target.x-start.x)*scroll.scrollingDeltaX<0 && (s.target.z-start.z)*scroll.scrollingDeltaY<0)
      s.angle=0.22
      s.focus(2237,-2520,360)
      s.elev=1.54;s.cameraPose()
      RunLoop.current.run(until:Date().addingTimeInterval(0.4))
      s.mode=11
      simulate(.leftMouseDown,0,0);simulate(.leftMouseUp,0,0)
      print("picked",s.chosen,s.msg)
      precondition(s.chosen.contains(3784),"tower hit")
      simulate(.leftMouseDown,0,0);simulate(.leftMouseDragged,16,10)
      precondition(!s.originals.isEmpty && s.moving.position.x != 0)
      simulate(.leftMouseUp,16,10)
      precondition(s.d.changes?.values.first?.dx != 0 && s.d.changes?.count==1)
      s.undo();s.mode=11;s.chosen=[3784]
      s.applyBuildings("尺寸"){_,e in e.width=35;e.depth=28}
      precondition(s.d.changes?.values.first?.width==35)
      for m in 0...8 {
        s.applyBuildings("重建"){_,e in e.model=m;e.floors=5}
        precondition(s.d.changes?.values.first?.model==m)
      }
      precondition(s.hits[ObjectIdentifier(s.features)]?.contains(3784)==true)
      precondition(s.hits[ObjectIdentifier(s.base)]?.contains(3784) != true)
      let check=try! s.decode(JSONEncoder().encode(s.current()))
      precondition(check.changes?.values.first?.floors==5)
      print("drag, resize, rebuild, decode passed")
      for _ in 0..<10{s.undo()};s.mode=11
      simulate(.leftMouseDown,-98,-95,shift:true);simulate(.leftMouseDragged,95,98)
      precondition(s.marquee != nil)
      simulate(.leftMouseUp,95,98)
      precondition(s.chosen.contains(3784) && s.marquee==nil)
      print("box",s.chosen.count)
      s.d.poly=[2110,-2660,2380,-2660,2380,-2400,2110,-2400]
      s.captureRegion();s.path();s.category=3;s.selectArea()
      let saved=s.chosen
      print("tower area",saved.count)
      precondition(saved.count>=2 && saved.contains(3784))
      s.applyBuildings("高度"){_,e in e.scale=0.75;e.finish=1}
      precondition(s.d.changes?.count==saved.count)
      s.adjustDensity(50)
      precondition(s.chosen.count==saved.count/2)
      let edited=try! JSONEncoder().encode(s.current())
      let restored=try! s.decode(edited)
      precondition(restored.changes==s.d.changes)
      s.undo();precondition(s.d.changes!.values.allSatisfy{$0.finish==1})
      s.restore(restored);s.selectArea()
      precondition(s.chosen.count==saved.count/2)
      s.showRemoved=true;s.selectArea();precondition(s.chosen==saved)
      s.showRemoved=false;s.selectArea()
      s.elev=0.94;s.cameraPose()
      s.chosen=[3784]
      s.applyBuildings("街区重建"){_,e in e.width=36;e.depth=25;e.floors=16;e.model=2;e.scale=1;e.finish=0}
      precondition(s.hits[ObjectIdentifier(s.features)]?.contains(3784)==true)
      try! JSONEncoder().encode(s.current()).write(to:URL(fileURLWithPath:"街区调整示例.json"))
      snap("01-街区选楼")
      try! s.testFlight(["--studio-shot",URL(fileURLWithPath:"02-街区试飞.png").path])
      s.process!.waitUntilExit()
      precondition(s.process!.terminationStatus==0)
      s.restore(Draft())
      s.go(2);s.elev=1.568;s.cameraPose()
      s.category=1
      s.selectBox(s.bounds,more:false)
      print("house box",s.chosen.count,s.bounds)
      precondition(!s.chosen.isEmpty)
      s.chosen=[s.chosen.min()!]
      s.moveBuildings(0.5,0)
      print("move",s.msg,s.chosen,s.d.changes as Any)
      precondition(s.d.changes?.values.first?.dx==0.5)
      s.undo()
      precondition(s.d.changes==nil)
      s.restore(Draft())
      print("kit names",Studio.kitNames.count)
      precondition(Studio.kitNames.count==46)
      for id in [0,39,40,45] {
        s.restore(Draft())
        var found=false
        search: for x in stride(from:-1800,through:2000,by:65){ for z in stride(from:2400,through:4200,by:65){
          if s.change(Int32(40+id),[Float(x),Float(z)]){found=true;break search}
        }}
        print("placed",id,found,s.d.layer.suffix(4))
        precondition(found && s.d.layer[9+2*Int(s.d.layer[3])]==Float(id))
      }
      print("kit placement passed")
      s.restore(Draft())
      s.sample();s.plan()
      precondition(!s.lots.isEmpty)
      s.category=5;s.selectArea()
      let n=s.chosen.count
      precondition(n>0)
      s.applyBuildings("旋转"){_,e in e.angle=0.2}
      let reload=try! s.decode(JSONEncoder().encode(s.current()))
      precondition(reload.changes?.count==n)
      let layer=s.flightLayer()
      precondition(valid(layer,layer.count))
      print("STUDIO 06 METAL OK",Building.all.count,"sites",n,"new lots")
      app.terminate(nil)
      return
    }
    s.mode=5
    let ref=s.target.x
    simulate(.leftMouseDown,0,0);simulate(.leftMouseDragged,73,10);simulate(.leftMouseUp,73,10)
    precondition(abs(ref-s.target.x)>10,"pan")
    let moved=s.target.x
    simulate(.leftMouseDown,78,32,option:true);simulate(.leftMouseUp,78,32,option:true)
    precondition(abs(moved-s.target.x)>10,"pivot")
    s.mode=1
    for offset in [-90.0,90.0] {
      simulate(.leftMouseDown,offset-50,-50);simulate(.leftMouseDragged,offset+50,-50)
      simulate(.leftMouseDragged,offset+50,50);simulate(.leftMouseDragged,offset-50,50);simulate(.leftMouseUp,offset-50,50)
    }
    precondition(s.regions.count==2,"trace")
    s.restore(Draft())
    s.mode=2
    simulate(.leftMouseDown,0,0);simulate(.leftMouseDragged,40,5);simulate(.leftMouseUp,40,5)
    precondition(s.d.layer[3]>0,"sculpt")
    s.restore(Draft())
    print("MAC INPUT OK")
    s.verifyEditing()
    snap("862-zones")
    s.verifyLake()
    snap("863-lake")
    s.verifyRoads()
    snap("864-roads")
    s.restore(Draft())
    s.whole()
    
    s.go(1)
    
    s.sample()
    s.plan()
    precondition(s.count > 0 && s.roads > 0 && s.renderingAPI == .metal)
    
    let a = s.current()
    let data = try! JSONEncoder().encode(a)
    try! data.write(to: URL(fileURLWithPath: "WestBay-03.json"))
    let restored = try! s.decode(data)
    precondition(restored.layer == s.d.layer)
    s.undo()
    precondition(s.count == 0)
    s.restore(restored)
    s.focus(a.layer[1], a.layer[2], 142)
    s.msg = "已载入规划"
    s.angle = 2.56
    s.elev = 0.52
    s.cameraPose()
    
    print("STUDIO METAL", s.count, s.roads, s.area)
    let old = try! s.decode(Data(contentsOf: URL(fileURLWithPath: "WestBay.json")))
    precondition(old.layer[4] == 64)
    try! s.testFlight(["--studio-shot", URL(fileURLWithPath: "865-flight.png").path])
    s.process!.waitUntilExit()
    precondition(s.process!.terminationStatus == 0)
    try! s.testFlight(["--smoke"])
    s.process!.waitUntilExit()
    precondition(s.process!.terminationStatus == 0)
    s.go(5)
    precondition(s.pick(event) != nil)
    s.go(4)
    precondition(s.pick(event) != nil)
    s.restore(Draft())
    s.coastSample()
    s.plan()
    precondition(s.count >= 25 && s.roads > 1)
    let coastal = try! JSONEncoder().encode(s.current())
    try! coastal.write(to: URL(fileURLWithPath: "NorthBay-03.json"))
    print("NORTH BAY", s.count, s.roads, s.area)
    
    try! s.testFlight(["--studio-shot", URL(fileURLWithPath: "866-coast-flight.png").path])
    s.process!.waitUntilExit()
    precondition(s.process!.terminationStatus == 0)
    s.verifyLake()
    try! s.testFlight(["--studio-shot", URL(fileURLWithPath: "869-lake-flight.png").path])
    s.process!.waitUntilExit()
    precondition(s.process!.terminationStatus == 0)
    print("STUDIO PASSED")
    app.terminate(nil)
  }
}
app.run()
