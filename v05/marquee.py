from pathlib import Path
p=Path('Studio.swift');s=p.read_text().replace('  var hits=', '''  @Published var marquee:CGRect?
  var anchor:CGPoint?
  var hits=''').replace('cursor.isHidden=true; if flying','cursor.isHidden=true;anchor=nil;marquee=nil; if flying')
s=s.replace('if mode==11{selectBuilding(prev,more:e.modifierFlags.contains(.shift));return}', 'if mode==11{anchor=prev;return}').replace('    if !dragging && hypot(dx,dy)<2{return}', '''    if mode==11,let a=anchor{
      guard hypot(pt.x-a.x,pt.y-a.y)>4 || dragging else{return}
      dragging=true
      marquee=CGRect(x:min(a.x,pt.x),y:min(a.y,pt.y),width:abs(pt.x-a.x),height:abs(pt.y-a.y))
      return
    }
    if !dragging && hypot(dx,dy)<2{return}''').replace('    if !dragging && (mode==0 || mode==5)', '''    if mode==11,let a=anchor {
      let more=e.modifierFlags.contains(.shift)
      if let box=marquee{selectBox(box,more:more)}else{selectBuilding(a,more:more)}
      anchor=nil;marquee=nil;return
    }
    if !dragging && (mode==0 || mode==5)''')
s=s.replace('          ForEach(s.pins.indices', '''          if let box=s.marquee{
              Rectangle().fill(Color.mint.opacity(0.14)).overlay(Rectangle().stroke(Color.mint,lineWidth:1.5))
              .frame(width:box.width,height:box.height).position(x:box.midX,y:s.bounds.height-box.midY)
          }
          ForEach(s.pins.indices''')
s=s.replace('    selected=id\n    guard','    chosen=[];selected=id\n    guard').replace('if mode==1{selected=nil;', 'if mode==1{chosen=[];selected=nil;')
s=s.replace('if mode==11{anchor=prev;return}', 'if mode==11{anchor=prev;return}').replace('    msg = "环视模式下双击地面进入近景"', '    chosen=[];msg = "环视模式下双击地面进入近景"')
s=s.replace('      let write','      let write').replace('panel.nameFieldStringValue = "SkyArc-规划.json"','panel.nameFieldStringValue = "SkyArc-街区规划05.json"')
p.write_text(s)
p=Path('Buildings.swift');s=p.read_text().replace('    func selectArea(){','''    func selectBox(_ rect:CGRect,more:Bool){
        var found=Set<Int>()
        for b in Array(Building.all.values)+Array(lots.values) where category==0 || b.kind==category {
            let e=state(b)
            if e.finish==5 && !showRemoved {continue}
            let p=projectPoint(V(b.x+e.dx,b.y+e.dy+b.h*e.scale/2,b.z+e.dz))
            if p.z>=0 && p.z<=1 && rect.contains(CGPoint(x:p.x,y:p.y)){found.insert(b.id)}
        }
        chosen=more ? chosen.union(found):found
        msg="框选按楼体中心判断 · 共 \\(chosen.count) 栋"
    }
    func selectArea(){''').replace('点击楼体单选，Shift 加选或取消。可先圈选一个街区，再按类型批量调整。','点选单栋，拖动框选小区，Shift 加选。框选包含遮挡楼栋，建议先切到俯视。')
s=s.replace('Spacer();Button("取消选择")','Spacer();Button("俯视"){s.elev=1.568;s.angle=0;s.cameraPose()};Button("取消选择")')
s=s.replace('    @State private var confirm=false','    @State private var confirm=false\n    @State private var removeAll=false')
s=s.replace('Button("疏减"){confirm=true}','Button("疏减"){removeAll=false;confirm=true}').replace('percent=100;confirm=true','removeAll=true;confirm=true').replace('对选中且可见的建筑疏减 \\(Int(percent))%','对所选未拆建筑疏减 \\(removeAll ? 100:Int(percent))%').replace('s.adjustDensity(Int(percent))','s.adjustDensity(removeAll ? 100:Int(percent))')
s=s.replace('if !more{chosen=[]}', 'if !more{chosen=[]}')
p.write_text(s)
p=Path('main.swift');s=p.read_text().replace('      s.d.poly=[2110','''      simulate(.leftMouseDown,-98,-95);simulate(.leftMouseDragged,95,98)
      precondition(s.marquee != nil)
      simulate(.leftMouseUp,95,98)
      precondition(s.chosen.contains(3784) && s.marquee==nil)
      print("box",s.chosen.count)
      s.d.poly=[2110''').replace('      s.sample();s.plan()', '''      s.go(2);s.elev=1.568;s.cameraPose()
      s.category=1
      s.selectBox(s.bounds,more:false)
      precondition(!s.chosen.isEmpty)
      s.chosen=[s.chosen.min()!]
      s.moveBuildings(0.5,0)
      precondition(s.d.changes?.values.first?.dx==0.5)
      s.undo()
      precondition(s.d.changes==nil)
      s.restore(Draft())
      s.sample();s.plan()''',1)
p.write_text(s)
