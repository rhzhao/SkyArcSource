from pathlib import Path
p=Path('Studio.swift')
s=p.read_text()
def sub(a,b):
 global s
 assert a in s,a
 s=s.replace(a,b,1)
sub('  var format: String?', '  var changes: [String:BuildingEdit]?\n  var format: String?')
sub('  @Published var mode', '''  @Published var chosen=Set<Int>() { didSet { highlight() } }
  @Published var category=0
  @Published var showRemoved=false
  var hits=[ObjectIdentifier:[Float]]()
  var lots=[Int:Building]()
  let glow=SCNNode()
  @Published var mode''')
sub('LastDraft04.json','LastDraft05.json')
sub('      if !testing,let bytes=try? Data(contentsOf:backupURL)', '''      let old=backupURL.deletingLastPathComponent().appendingPathComponent("LastDraft04.json")
      let source=FileManager.default.fileExists(atPath:backupURL.path) ? backupURL:old
      if !testing,let bytes=try? Data(contentsOf:source)''')
sub('root.rootNode.addChildNode(cursor)','root.rootNode.addChildNode(cursor);root.rootNode.addChildNode(glow)')
sub('    guard\n      preview(\n        d.layer, d.layer.count,','''    let data=part==0 ? d.layer:flightLayer()
    packet=[]
    guard
      preview(
        data, data.count,''')
sub('      node.geometry = nil','      hits[ObjectIdentifier(node)]=[];node.geometry = nil')
sub('    let pts = SCNGeometrySource(','''    if part != 0 {hits[ObjectIdentifier(node)]=packet}
    let pts = SCNGeometrySource(''')
sub('    geometry(features, 2)','    geometry(features, 2)\n    lots=Self.newLots(d.layer);highlight()')
sub('    d = a\n    mode=0','    chosen=[];showRemoved=false;d = a\n    mode=0')
sub('    if let p=pick(e){beginAt(p)}','    if mode==11{selectBuilding(prev,more:e.modifierFlags.contains(.shift));return}\n    if let p=pick(e){beginAt(p)}')
sub('    return a\n  }\n#if os(macOS)\n  func file','''    if let edits=a.changes,!edits.isEmpty{
      let catalog=Self.newLots(a.layer)
      guard edits.allSatisfy({ key,e in
        guard let id=Int(key),let b=Building.all[id] ?? catalog[id],b.key==keyName(key,id),e.valid else{return false}
        return abs(b.x+e.dx)<=24576 && abs(b.z+e.dz)<=24576
      }) else {throw CocoaError(.fileReadCorruptFile)}
    }
    return a
  }
#if os(macOS)
  func file'''.replace('let id=Int(key),let b=Building.all[id] ?? catalog[id],b.key==keyName(key,id)','let b=Building.byKey[key] ?? catalog.values.first(where:{$0.key==key})'))
sub('    if d.layer[4] == 0 && d.layer[3] == 0','    if !(d.changes ?? [:]).isEmpty || (d.layer[4] == 0 && d.layer[3] == 0)')
sub('    try d.layer.withUnsafeBytes','    let export=flightLayer()\n    guard valid(export,export.count) else{throw CocoaError(.fileWriteUnknown)}\n    try export.withUnsafeBytes')
sub('"降低","建筑"','"降低","放置"')
sub('"退水","取高"]','"退水","取高","选楼"]')
sub('"eraser","eyedropper"]','"eraser","eyedropper","building.2.crop.circle"]')
sub('if i==4{tab=2}', 'if i==4{tab=2};if i==11{tab=3}')
sub('     HStack{Button("西湾示例")','''     Button("编辑圈内建筑"){s.category=0;s.selectArea();tab=3}.disabled(s.active==nil).buttonStyle(.borderedProminent)
     HStack{Button("西湾示例")''')
sub('      tools([0,5,1,4])','      tools([0,5,1,11,4])')
sub('Text("规划").tag(2)}','Text("规划").tag(2);Text("建筑").tag(3)}')
sub('      ScrollView{VStack(alignment:.leading){','''      .onChange(of:tab){value in if value==3{s.mode=11}else if s.mode==11{s.mode=0}}
      ScrollView{VStack(alignment:.leading){''')
sub('else{planning}}','else if tab==3{BuildingTools(s:s)}else{planning}}')
sub('if m==1{tab=0}', 'if m==11{tab=3};if m==1{tab=0}')
sub('panel.frame(width:328)','panel.frame(width:356)')
s=s.replace('SkyArc Studio 04','SkyArc Studio 05').replace('STUDIO   04','STUDIO   05')
p.write_text(s)
