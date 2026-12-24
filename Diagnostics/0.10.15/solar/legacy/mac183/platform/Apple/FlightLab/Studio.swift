#if os(iOS) || os(macOS)
#if os(macOS)
import Cocoa
typealias Ink = NSColor
#else
import UIKit
typealias Ink = UIColor
#endif
import UniformTypeIdentifiers
import SceneKit
import SwiftUI

typealias V = SCNVector3
typealias Emit = @convention(c) (UnsafePointer<Float>, Int, UnsafePointer<UInt32>, Int) -> Void
@_silgen_name("sa_preview") func preview(
  _ layer: UnsafePointer<Float>, _ n: Int, _ x: Float, _ z: Float, _ d: Float, _ part: Int32,
  _ send: Emit
) -> Bool
@_silgen_name("sa_edit") func edit(
  _ layer: UnsafePointer<Float>, _ n: Int, _ points: UnsafePointer<Float>, _ length: Int,
  _ mode: Int32, _ density: Int, _ style: Int, _ send: Emit
) -> Bool
@_silgen_name("sa_validate") func valid(_ layer: UnsafePointer<Float>, _ n: Int) -> Bool
@_silgen_name("sa_ground") func ground(_ x: Float, _ z: Float) -> Float
// The C bridge delivers buffers on the caller's thread before returning.
private var packet = [Float]()
private var vertices = Data()
private var triangles = Data()
private let receive: Emit = { v, n, i, m in
  if m == 0 {
    packet = Array(UnsafeBufferPointer(start: v, count: n))
  } else {
    vertices = Data(bytes: v, count: n * 4)
    triangles = Data(bytes: i, count: m * 4)
  }
}
struct Region: Codable, Identifiable {
    var id = UUID()
    var name: String
    var district: String
    var requirements = ""
    var polygonXZ: [Float]
    var centerX: Float, centerZ: Float, areaM2: Double
    var radius: Float
}
struct Draft: Codable {
  var format: String? = "SkyArc Studio 06"
  var world: String? = "群山与海湾 · X/Z meters · origin 0,0 · extent ±24576"
  var regions: [Region]? = []
  var selected: UUID?
  var autoLink: Bool? = true
  var waterCells: Int?
  var rotation: CGFloat?, tilt: CGFloat?

  var layer: [Float] = [49002, -1200, 3100, 0, 0, 0]
  var poly = [Float]()
  var cx: Float = -1200, cz: Float = 3100
  var distance: CGFloat = 1680
  var style = 1, density = 2
}
struct Legacy: Decodable {
  let h: [Float], poly: [Float], lots: [[Float]], roads: [[Float]], cx: Float, cz: Float
  func convert() throws -> Draft {
    guard h.count == 257 * 257, abs(cx) < 23552, abs(cz) < 23552, poly.count % 2 == 0,
      lots.count <= 1500, roads.count <= 2000
    else { throw CocoaError(.fileReadCorruptFile) }
    var result = Draft()
    result.cx = cx
    result.cz = cz
    result.poly = poly.enumerated().map { $0.element + ($0.offset % 2 == 0 ? cx : cz) }
    var a: [Float] = [49002, cx, cz, 0, Float(lots.count), Float(roads.count)]
    for z in 0...256 {
      for x in 0...256 {
        let gx = Int(cx) + x * 8 - 1024
        let gz = Int(cz) + z * 8 - 1024
        if gx % 16 == 0 && gz % 16 == 0 {
          let y = h[z * 257 + x]
          if abs(y - ground(Float(gx), Float(gz))) > 0.01 && y > 0 {
            a += [Float((gz / 16 + 1536) * 3073 + gx / 16 + 1536), y]
            a[3] += 1
          }
        }
      }
    }
    for (i, l) in lots.enumerated() {
      guard l.count == 3 else { throw CocoaError(.fileReadCorruptFile) }
      a += [cx + l[0], cz + l[1], 0, Float(l[2] > 35 ? 40 + i % 6 : i % 40)]
    }
    for r in roads {
      guard r.count == 4 else { throw CocoaError(.fileReadCorruptFile) }
      a += [2, cx + r[0], cz + r[1], cx + r[2], cz + r[3]]
    }
    result.layer = a
    return result
  }
}
func rgb(_ hex:Int) -> Ink {
   Ink(red: CGFloat(hex >> 16)/255,green: CGFloat(hex >> 8 & 255)/255,blue: CGFloat(hex & 255)/255,alpha:1)
}
func vector(_ x:CGFloat,_ y:CGFloat,_ z:CGFloat)->V{
#if os(macOS)
 return V(x,y,z)
#else
 return V(Float(x),Float(y),Float(z))
#endif
}
class Studio: SCNView, ObservableObject {
  @Published var mode = 0 { didSet { cursor.isHidden=true; if flying {fly()} } }
  @Published var regions=[Region]()
  @Published var selected:UUID?
  @Published var radius:Double=96; @Published var power:Double=10; @Published var level:Double=120
  @Published var autoLink=true; @Published var links=0
  @Published var pins=[(Int,CGPoint)]()
  @Published var showMenu=false
  var stroke=[Float](), previousMode=0
  var strokeBase=[Float]()
  var drawing=false, dragging=false, nextDraw=0.0
  let cursor=SCNNode()
  var backupWork:DispatchWorkItem?
  var backupURL: URL {
      FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0].appendingPathComponent("SkyArcStudio/LastDraft04.json")
  }
  var isBrush:Bool{[2,3,6,7,8,9].contains(mode)}
  var active:Int?{regions.firstIndex{$0.id==selected}}
  var testing:Bool{CommandLine.arguments.contains("--test") || CommandLine.arguments.contains("--studio-ui")}
  func backup(immediate: Bool=false) {
    if testing{return}
    backupWork?.cancel()
    let action=DispatchWorkItem{[weak self] in
       guard let self=self else{return}
       do{
         try FileManager.default.createDirectory(at:self.backupURL.deletingLastPathComponent(),withIntermediateDirectories:true)
         try JSONEncoder().encode(self.current()).write(to:self.backupURL,options:.atomic)
       }catch{self.msg="草稿未备份，请手动保存"}
    }
    backupWork=action
    if immediate{action.perform()}else{DispatchQueue.main.asyncAfter(deadline:.now()+0.6,execute:action)}
  }
  func resumeDraft(){
      if !testing,let bytes=try? Data(contentsOf:backupURL),let a=try? decode(bytes){
         restore(a);msg="已恢复上次草稿"
      } else if !testing, !FileManager.default.fileExists(atPath:backupURL.path),
                let url=Bundle.main.url(forResource:"Regions06",withExtension:"json"),
                let bytes=try? Data(contentsOf:url), let draft=try? decode(bytes) {
         restore(draft);msg="已载入新地形 · \(regions.count) 个规划区"
      }
  }
  @Published var msg = "拖动圈选，松开后自动闭合"
  @Published var density = 2
  @Published var style = 1
  @Published var count = 0
  @Published var area = 0
  @Published var roads = 0
  @Published var flying = false
  @Published var status = ""
  @Published var place = 0
  @Published var running = false
  let places: [(String, Float, Float, CGFloat)] = [
    ("西湾岛", -1200, 3100, 1680), ("滨海城区", 2290, -2670, 1250), ("北岸木屋", 2529, -4426, 195),
    ("主机场", 1160, 6200, 3900), ("南部海湾", 3456, 20544, 1800), ("东部山湖", 10150, -8010, 5200),
    ("半月湾", -7940, 4980, 950),
  ]
  var d = Draft(), history = [Draft](), terrain = SCNNode(), features = SCNNode(), base = SCNNode(),
    outline = SCNNode(), cam = SCNNode()
  var angle: CGFloat = 0.22, elev: CGFloat = 0.82, distance: CGFloat = 1680,
    target = V(-1200, 200, 3100)
  var prev = CGPoint.zero
  var refresh: DispatchWorkItem?
  let root = SCNScene()
#if os(macOS)
  var process: Process?
  @Published var assetID = 0
  @Published var assetHeading = 0.0
  static let assets: [String] = {
    let layer = Draft().layer
    guard preview(layer,layer.count,0,0,0,6,receive) else { return [] }
    return stride(from: 0, to: packet.count, by: 3).map { i in
      let id = i / 3
      return String(format: "%@ %02d   %.0f × %.0f m   高 %.0f m", id < 40 ? "住宅" : "高楼",
                    id < 40 ? id+1 : id-39, packet[i], packet[i+1], packet[i+2])
    }
  }()
#endif
  override init(frame: CGRect, options: [String: Any]? = nil) {
    super.init(
      frame: frame,
      options: [SCNView.Option.preferredRenderingAPI.rawValue: SCNRenderingAPI.metal.rawValue])
    scene = root
    antialiasingMode = .multisampling4X
    root.background.contents = rgb(0xb6d6df)
    cam.camera = SCNCamera()
    cam.camera!.zFar = 140000
    cam.camera!.fieldOfView = 49
    for n in [cam, base, features, terrain, outline] { root.rootNode.addChildNode(n) }
    pointOfView = cam
    root.rootNode.addChildNode(cursor)
    isPlaying=false
    allowsCameraControl=false
#if os(iOS)
    installGestures()
#else
    window?.acceptsMouseMovedEvents=true
#endif
    go(0)
  }
  required init?(coder: NSCoder) { fatalError() }
  func cameraPose() {
    cam.camera!.zNear = max(0.45, distance / 2800)
    cam.position = vector(
      CGFloat(target.x) + distance * sin(angle) * cos(elev), CGFloat(target.y) + distance * sin(elev),
      CGFloat(target.z) + distance * cos(angle) * cos(elev))
    cam.eulerAngles = vector(-elev, angle, 0); if !flying{updatePins()}
  }
  func focus(_ x: Float, _ z: Float, _ zoom: CGFloat) {
    target = V(x, height(x,z), z)
    distance = zoom
    angle = 0.22
    elev = 0.82
    cameraPose()
    rebuild(true)
  }
  func go(_ id: Int) {
    msg = "环视模式下双击地面进入近景"
    place = id
    let (_, x, z, r) = places[id]
    focus(x, z, r)
  }
  func whole() {
    target = V(0, 0, 0)
    angle = 0
    elev = 1.568
    distance = 62000
    mode = 0
    cameraPose()
    rebuild(true)
    msg = "双击任意地块进入近景"
  }
  func geometry(_ node: SCNNode, _ part: Int32) {
    vertices = Data()
    triangles = Data()
    guard
      preview(
        d.layer, d.layer.count, Float(target.x), Float(target.z), Float(distance), part, receive),
      !triangles.isEmpty
    else {
      node.geometry = nil
      return
    }
    let pts = SCNGeometrySource(
      data: vertices, semantic: .vertex, vectorCount: vertices.count / 28,
      usesFloatComponents: true, componentsPerVector: 3, bytesPerComponent: 4, dataOffset: 0,
      dataStride: 28)
    let colors = SCNGeometrySource(
      data: vertices, semantic: .color, vectorCount: vertices.count / 28, usesFloatComponents: true,
      componentsPerVector: 4, bytesPerComponent: 4, dataOffset: 12, dataStride: 28)
    let element = SCNGeometryElement(
      data: triangles, primitiveType: .triangles, primitiveCount: triangles.count / 12,
      bytesPerIndex: 4)
    let mesh = SCNGeometry(sources: [pts, colors], elements: [element])
    let mat = SCNMaterial()
    mat.lightingModel = .constant
    mat.isDoubleSided = true
    mesh.materials = [mat]
    node.geometry = mesh
    vertices = Data()
    triangles = Data()
  }
  func path() {
    outline.childNodes.forEach { $0.removeFromParentNode() }
    for (i,r) in regions.enumerated() where selected != r.id {
        outlinePolygon(r.polygonXZ, false,i)
    }
    outlinePolygon(d.poly,true,active ?? regions.count)
    updatePins()
  }
  func outlinePolygon(_ p:[Float], _ chosen:Bool,_ index:Int){
    var sum: Double = 0
    var pts = [V]()
    var idx = [Int32]()
    for i in stride(from: 0, to: p.count, by: 2) {
      let j = (i + 2) % p.count
      let x = p[i]
      let z = p[i + 1]
      let u = p[j]
      let v = p[j + 1]
      sum += Double(x) * Double(v) - Double(u) * Double(z)
      let len = hypot(x - u, z - v)
      if len < 0.1 { continue }
      let width = Float(max(0.9, distance / 545))
      let dx = (z - v) / len * width
      let dz = (u - x) / len * width
      let n = max(1,min(220,Int(len/max(14,Float(distance)*0.004))))
      for k in 0...n {
        let t = Float(k) / Float(n)
        let a = x + (u - x) * t
        let b = z + (v - z) * t
        let y = ground(a, b) + max(width, 5)
        let q = Int32(pts.count)
        pts += [V(a - dx, y, b - dz), V(a + dx, y, b + dz)]
        if k > 0 { idx += [q - 2, q - 1, q, q, q - 1, q + 1] }
      }
    }
    if chosen {area = Int(abs(sum) / 20000)}
    if !idx.isEmpty {
      let mesh = SCNGeometry(
        sources: [SCNGeometrySource(vertices: pts)],
        elements: [SCNGeometryElement(indices: idx, primitiveType: .triangles)])
      let mat = SCNMaterial()
      mat.lightingModel = .constant
      mat.isDoubleSided = true
      mat.diffuse.contents = rgb(chosen ? 0x58ffe0 : [0xFFBD5B,0xB09CFF,0xFF866E][index%3])
      mat.readsFromDepthBuffer = false
      mat.writesToDepthBuffer = false
      mesh.materials = [mat]
      let line = SCNNode(geometry: mesh)
      line.renderingOrder = 100
      outline.addChildNode(line)
    }
  }
  func rebuild(_ survey: Bool = false) {
    refresh?.cancel()
    geometry(terrain, 0)
    if survey { geometry(base, 1) }
    geometry(features, 2)
    path()
    links = Int(sampleAt(Float(target.x),Float(target.z))[2])
    count = Int(d.layer[4])
    roads = Int(d.layer[5])
    status = "X \(Int(target.x))    Z \(Int(target.z))    ·    \(Int(distance)) m"
  }
  func deferred() {
    refresh?.cancel()
    let task = DispatchWorkItem { [weak self] in self?.rebuild(true) }
    refresh = task
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.16, execute: task)
  }
  func current() -> Draft {
    var a = d
    a.cx = Float(target.x)
    a.cz = Float(target.z)
    a.distance = distance
    a.style = style
    a.density = density
    a.regions=regions
    a.selected=selected
    a.autoLink=autoLink
    a.rotation=angle
    a.tilt=elev
    a.format="SkyArc Studio 06"
    a.world=Draft().world
    a.waterCells=Int(sampleAt(a.cx,a.cz)[3])

    return a
  }
  func saveUndo() {
    history.append(current())
    if history.count > 16 { history.removeFirst() }
  }
  func restore(_ a: Draft) {
    d = a
    mode=0
    autoLink=a.autoLink ?? true
    regions=a.regions ?? []
    selected=a.selected
    if let i=active{d.poly=regions[i].polygonXZ}
    else if d.poly.count>=6 {captureRegion()}
    style = a.style
    density = a.density
    focus(a.cx, a.cz, a.distance)
    angle=a.rotation ?? 0.22
    elev=min(1.568,max(0.12,a.tilt ?? 0.82))
    cameraPose()
    backup()
  }
  func undo() {
    if let s = history.popLast() {
      restore(s)
      msg = "已撤销"
    }
  }
  func canClearPlans(keepingTerrain: Bool) -> Bool {
    count > 0 || roads > 0 || (!keepingTerrain && d.layer.count > 6)
      || regions.contains { !$0.requirements.isEmpty }
  }
  func clearPlans(keepingTerrain: Bool) {
    guard !drawing, canClearPlans(keepingTerrain: keepingTerrain) else { return }
    let before = current()
    var cleared = before
    if keepingTerrain {
      if count > 0 || roads > 0 {
        guard edit(before.layer, before.layer.count, [0,0], 2, 14, density, style, receive) else {
          msg = "清除失败，原规划已保留"
          return
        }
        cleared.layer = packet
      }
    } else {
      cleared.layer = [49002, before.layer[1], before.layer[2], 0, 0, 0]
      cleared.waterCells = 0
    }
    cleared.regions = regions.map { region in
      var copy = region
      copy.requirements = ""
      return copy
    }
    history.append(before)
    if history.count > 16 { history.removeFirst() }
    restore(cleared)
    msg = "已清除全部规划 · 保留 \(regions.count) 个圈选区域 · 可撤销"
  }
  func coastSample() {
    saveUndo()
    mode = 0
    place = 4
    focus(3250, 21400, 1480)
    d.poly = [2750, 20950, 3700, 20950, 3700, 21850, 2750, 21850]
    captureRegion()
    path()
    msg = "已圈选南湾沿岸，点击自动规划"
  }
  func sample() {
    saveUndo()
    go(0)
    let p: [Float] = [
      -620, -255, -310, -409, 150, -402, 511, -246, 660, 102, 375, 478, -180, 566, -575, 365,
    ]
    d.poly = p.enumerated().map { $0.element + ($0.offset % 2 == 0 ? -1200 : 3100) }
    captureRegion()
    path()
    msg = "已圈选西湾，点击自动规划"
  }
  func change(_ action: Int32, _ values: [Float]) -> Bool {
    guard edit(d.layer, d.layer.count, values, values.count, action, density, style, receive) else {
      return false
    }
    d.layer = packet
    backup()
    return true
  }
  func plan() {
    guard d.poly.count >= 6 else {
      msg = "请先圈出一片可建设区域"
      return
    }
    let old = current()
    let before = count
    let oldLinks=links
    guard change(autoLink ? 11 : 1, d.poly) else {
      msg = "没有可用地块。请避开建成区、陡坡和水域，或缩小规划范围。"
      return
    }
    history.append(old)
    if history.count > 16 { history.removeFirst() }
    mode = 0
    rebuild()
    msg = "新增 \(count-before) 栋 · 共 \(roads) 条道路" + (autoLink ? (links>oldLinks ? "，已接驳" : "，未找到安全接点") : "")
  }
  func sampleAt(_ x:Float,_ z:Float)->[Float]{
    if preview(d.layer,d.layer.count,x,z,0,4,receive){return packet}
    return [ground(x,z),0,0,0]
  }
  func height(_ x:Float,_ z:Float)->Float{let a=sampleAt(x,z);return max(a[0],a[1])}
  func pickAt(_ pt:CGPoint)->V?{
    hitTest(pt,options:[.rootNode:terrain,.searchMode:SCNHitTestSearchMode.closest.rawValue,.backFaceCulling:false]).first?.worldCoordinates
  }
  func updatePins(){
    guard bounds.width>0 else{return}
    pins=regions.enumerated().compactMap{i,r in
      let p=projectPoint(V(r.centerX,ground(r.centerX,r.centerZ),r.centerZ))
      guard p.z>=0 && p.z<=1 else{return nil}
      var pt=CGPoint(x:CGFloat(p.x),y:CGFloat(p.y))
#if os(macOS)
      pt.y=bounds.height-pt.y
#endif
      return bounds.contains(pt) ? (i,pt):nil
    }
  }
  func captureRegion(){
    let a=d.poly
    guard a.count>=6,regions.count<4096 else{return}
    var x0:Float=25000,x1:Float = -25000,z0:Float=25000,z1:Float = -25000, area:Double=0
    for i in stride(from:0,to:a.count,by:2){
      x0=min(x0,a[i]);x1=max(x1,a[i]);z0=min(z0,a[i+1]);z1=max(z1,a[i+1])
      let j=(i+2)%a.count
      area+=Double(a[i])*Double(a[j+1])-Double(a[i+1])*Double(a[j])
    }
    guard abs(area)>2 else{return}
    let x=(x0+x1)/2,z=(z0+z1)/2
    let dist:((String,Float,Float,CGFloat))->Float={hypot($0.1-x,$0.2-z)}
    let ref=places.min{dist($0)<dist($1)}!
    let whereAt=dist(ref)<480 ? ref.0 : String(format:"%@ 旁 %.1f km",ref.0,dist(ref)/1000)
    let r=Region(name:"区域 \(regions.count+1) · "+ref.0,district:whereAt,polygonXZ:a,centerX:x,centerZ:z,areaM2:abs(area)/2,radius:max(x1-x0,z1-z0)/2)
    regions.append(r);selected=r.id;backup()
  }
  func choose(_ id:UUID, jump:Bool=true){
    selected=id
    guard let i=active else{return}
    let r=regions[i];d.poly=r.polygonXZ;mode=0
    if jump {focus(r.centerX,r.centerZ, min(77000,max(150,CGFloat(r.radius)*3.7)))}else{path()}
    msg=r.district;backup()
  }
  func removeRegion(){
    guard let i=active else{return}
    saveUndo();regions.remove(at:i);selected=nil;d.poly=[];path();backup();msg="已删除标记，保留建筑和地形"
  }
  func panBy(_ dx:CGFloat,_ dy:CGFloat){
    let scale=distance*0.9/max(300,bounds.height)
    let a=dx*scale,b=dy*scale/max(0.35,sin(elev))
    let x=max(-24576,min(24576,CGFloat(target.x)-a*cos(angle)+b*sin(angle)))
    let z=max(-24576,min(24576,CGFloat(target.z)+a*sin(angle)+b*cos(angle)))
    target=V(Float(x),height(Float(x),Float(z)),Float(z))
    cameraPose();deferred()
  }
  func scaleBy(_ factor:CGFloat,at pt:CGPoint){
    let old=distance
    distance=min(78000,max(48,distance*factor))
    if let p=pickAt(pt){
      let k=Float(1-distance/old)
      let x=max(-24576,min(24576,Float(target.x)+k*Float(p.x-target.x)))
      let z=max(-24576,min(24576,Float(target.z)+k*Float(p.z-target.z)))
      target=V(x,height(x,z),z)
    }
    cameraPose();deferred()
  }
  func centerAt(_ pt:CGPoint, zoom:Bool=false){
    guard let p=pickAt(pt) else{return}
    target=p
    if zoom {distance=max(50,min(1600,distance*0.36))}
    cameraPose();deferred();msg="已移动旋转中心 · 高程 \(Int(p.y)) m"
  }
  func orbit(_ dx:CGFloat,_ dy:CGFloat){
    angle-=dx*0.008;elev=min(1.568,max(0.12,elev+dy*0.008));cameraPose()
  }
  func showCursor(_ p:V){
    guard isBrush else{return}
    if cursor.geometry==nil{
      let ring=SCNTorus(ringRadius:1,pipeRadius:0.017)
      let m=SCNMaterial();m.lightingModel = .constant;m.diffuse.contents=rgb(0xffcf64)
      m.readsFromDepthBuffer=false;m.writesToDepthBuffer=false;ring.materials=[m]
      cursor.geometry=ring;cursor.renderingOrder=120
    }
    cursor.isHidden=false;cursor.position=p;cursor.scale=V(Float(radius),Float(radius),Float(radius))
  }
  func beginAt(_ p:V){
    if mode==10{level=Double(round(p.y));mode=previousMode;msg="已取样 \(Int(level)) m";return}
    guard mode != 0 && mode != 5 else{return}
    saveUndo();drawing=true;strokeBase=d.layer;stroke=[];nextDraw=0
    if mode==1{selected=nil;d.poly=[];msg="松开即新增区域"}
    addAt(p)
  }
  func addAt(_ p:V){
    guard drawing else{return}
    let x=Float(p.x),z=Float(p.z)
    if mode==1{
      let a=d.poly
      if a.count>=2 && hypot(a[a.count-2]-x,a.last!-z)<max(1,Float(distance)/190){return}
      if a.count<8192{d.poly += [x,z];path()}
    }else if mode==4{
      #if os(macOS)
      let placed = change(13,[x,z,Float(assetID),Float(assetHeading * .pi / 180)])
      #else
      let placed = change(4,[x,z])
      #endif
      if placed { rebuild(); msg="已放置建筑" }
      else { _ = history.popLast(); msg="请避开道路、水体、陡坡和已有建筑" }
    }else if isBrush{
      showCursor(p)
      if stroke.count>1 && hypot(stroke[stroke.count-2]-x,stroke.last!-z)<max(1,Float(radius)/8){return}
      if stroke.count<8188{stroke += [x,z]}
      if CACurrentMediaTime()>=nextDraw{paintStroke();geometry(terrain,0);nextDraw=CACurrentMediaTime()+0.07}
    }
  }
  func paintStroke(){
    guard !stroke.isEmpty else{return}
    d.layer=strokeBase
    let v=[Float(radius),Float(power),Float(level),0]+stroke
    if !change(Int32(20+mode),v){msg="此处受保护或水位无效，请移至空地再试"}
    else{msg="已修改 · \(Int(d.layer[3])) 个高程点"}
  }
  func finishStroke(cancel:Bool=false){
    guard drawing else{return}
    drawing=false
    defer{stroke=[];strokeBase=[]}
    if cancel{undo();return}
    if mode==1{
      captureRegion()
      if selected==nil {undo();msg="请拖动圈出完整区域";return}
      path();msg="已标记 \(regions.count) 处 · 可继续圈选"
#if os(iOS)
      showMenu=true
#endif
    }else if isBrush{
      paintStroke()
      target=V(Float(target.x),height(Float(target.x),Float(target.z)),Float(target.z))
      rebuild();cameraPose()
    }
    backup()
  }
#if os(macOS)
  override var acceptsFirstResponder:Bool{true}
  override func acceptsFirstMouse(for event:NSEvent?)->Bool{true}
  func local(_ e:NSEvent)->CGPoint{convert(e.locationInWindow,from:nil)}
  func pick(_ e:NSEvent)->V?{pickAt(local(e))}
  override func scrollWheel(with e:NSEvent){
    if e.hasPreciseScrollingDeltas && !e.modifierFlags.contains(.option){
      panBy(-e.scrollingDeltaX, -e.scrollingDeltaY)
    }else{scaleBy(exp(-e.scrollingDeltaY*(e.hasPreciseScrollingDeltas ? 0.012:0.08)),at:local(e))}
  }
  override func magnify(with e:NSEvent){scaleBy(exp(-e.magnification),at:local(e))}
  override func rotate(with e:NSEvent){angle-=CGFloat(e.rotation)*CGFloat.pi/180;cameraPose()}
  override func mouseMoved(with e:NSEvent){if isBrush,let p=pick(e){showCursor(p)}}
  override func mouseDown(with e:NSEvent){
    window?.makeFirstResponder(self);prev=local(e);dragging=false
    if e.modifierFlags.contains(.option){centerAt(prev);dragging=true;return}
    if mode==0 && e.clickCount>1{centerAt(prev,zoom:true);dragging=true;return}
    if let p=pick(e){beginAt(p)}
  }
  override func mouseDragged(with e:NSEvent){
    let pt=local(e);let dx=pt.x-prev.x,dy=pt.y-prev.y
    if !dragging && hypot(dx,dy)<2{return}
    prev=pt;dragging=true
    if mode==5 || (mode==0 && e.modifierFlags.contains(.shift)){panBy(dx,dy)}
    else if mode==0{orbit(dx,dy)}
    else if mode != 4,let p=pick(e){addAt(p)}
  }
  override func mouseUp(with e:NSEvent){
    if !dragging && (mode==0 || mode==5){centerAt(local(e))}
    finishStroke()
  }
  override func rightMouseDown(with e:NSEvent){prev=local(e)}
  override func rightMouseDragged(with e:NSEvent){let pt=local(e);panBy(pt.x-prev.x,pt.y-prev.y);prev=pt}
#else
  func installGestures(){
    let pinch=UIPinchGestureRecognizer(target:self,action:#selector(zoomTouch))
    let pan=UIPanGestureRecognizer(target:self,action:#selector(panTouch));pan.minimumNumberOfTouches=2
    let tap=UITapGestureRecognizer(target:self,action:#selector(tapTouch))
    let drag=UIPanGestureRecognizer(target:self,action:#selector(dragTouch));drag.maximumNumberOfTouches=1
    let rot=UIRotationGestureRecognizer(target:self,action:#selector(rotateTouch))
    for g in [pinch,pan,tap,drag,rot] as [UIGestureRecognizer]{g.delegate=self;addGestureRecognizer(g)}
  }
  @objc func zoomTouch(_ g:UIPinchGestureRecognizer){finishStroke(cancel:true);scaleBy(1/max(0.1,g.scale),at:g.location(in:self));g.scale=1}
  @objc func rotateTouch(_ g:UIRotationGestureRecognizer){finishStroke(cancel:true);angle+=g.rotation;g.rotation=0;cameraPose()}
  @objc func panTouch(_ g:UIPanGestureRecognizer){finishStroke(cancel:true);let t=g.translation(in:self);panBy(t.x,-t.y);g.setTranslation(.zero,in:self)}
  @objc func tapTouch(_ g:UITapGestureRecognizer){
    let pt=g.location(in:self)
    if mode==0 || mode==5{centerAt(pt)}
    else if let p=pickAt(pt){beginAt(p);finishStroke()}
  }
  @objc func dragTouch(_ g:UIPanGestureRecognizer){
    let pt=g.location(in:self),t=g.translation(in:self)
    if g.state == .cancelled || g.numberOfTouches>1{finishStroke(cancel:true);return}
    if mode==0{orbit(t.x,-t.y)}
    else if mode==5{panBy(t.x,-t.y)}
    else if mode != 4{
       if g.state == .began,let p=pickAt(CGPoint(x:pt.x-t.x,y:pt.y-t.y)){beginAt(p)}
       if let p=pickAt(pt){addAt(p)}
    }
    if g.state == .ended{finishStroke()}
    g.setTranslation(.zero,in:self)
  }
#endif
  func verifyEditing(){
    let mid=CGPoint(x:bounds.midX,y:bounds.midY)
    precondition(pickAt(mid) != nil)
    let old=target.x
    panBy(55,25);precondition(target.x != old)
    centerAt(CGPoint(x:mid.x+28,y:mid.y));let x=target.x
    orbit(90,12);precondition(target.x==x)
    scaleBy(0.81,at:mid)
    go(0);mode=1
    for j in 0...1{
      let x:Float = -1410+Float(j)*390
      let z:Float=3040
      beginAt(V(x-122,0,z-156));addAt(V(x+110,0,z-120));addAt(V(x+115,0,z+104));addAt(V(x-95,0,z+151));finishStroke()
      regions[j].name=["西湾 · 观景坡","西湾 · 林间住宅"][j]
      regions[j].requirements=["保留山脊和原有树木，设置一条步道。","沿等高线布置木屋，预留观景空间。"][j]
    }
    let bytes=try! JSONEncoder().encode(current())
    let a=try! decode(bytes)
    precondition(a.regions?.count==2 && a.regions![1].requirements==regions[1].requirements)
    removeRegion();precondition(regions.count==1);undo();precondition(regions.count==2)
    restore(a);choose(regions[0].id,jump:false)
    msg="2 处标记 · 已验证保存和恢复"
#if os(macOS)
    try! bytes.write(to:URL(fileURLWithPath:"Regions-03.json"))
#endif
  }
  func verifyLake(){
    restore(Draft());focus(-1200,3104,970)
    radius=144;level=Double(round(target.y)-3);mode=8
    beginAt(target);addAt(V(-1060,0,3104));finishStroke()
    let a=sampleAt(-1200,3104)
    precondition(a[1]==Float(level) && a[0]<a[1] && a[3]>8)
    let data=try! JSONEncoder().encode(current())
    let saved=try! decode(data)
    undo();precondition(sampleAt(-1200,3104)[3]==0)
    restore(saved)
    clearPlans(keepingTerrain: false)
    precondition(d.layer.count == 6 && sampleAt(-1200,3104)[3] == 0)
    undo()
    precondition(d.layer == saved.layer)
    mode=8
    msg="水位 \(Int(level)) m · 已重载"
#if os(macOS)
    try! data.write(to:URL(fileURLWithPath:"Lake-03.json"))
#endif
  }
  func verifyRoads(){
    restore(Draft());focus(2150,-1500,1400);d.poly=[1650,-1950,2600,-1950,2600,-1050,1650,-1050]
    captureRegion();path();plan();precondition(links==1 && count>0)
    regions[0].requirements = "测试接驳"
    let before = current()
    for keep in [true, false] {
      clearPlans(keepingTerrain: keep)
      let clean = try! decode(JSONEncoder().encode(current()))
      precondition(count == 0 && roads == 0 && links == 0 && !canClearPlans(keepingTerrain: keep))
      precondition(clean.selected == before.selected && clean.poly == before.poly)
      precondition(clean.regions?.count == 1 && clean.regions?[0].requirements == "")
      precondition(keep ? clean.layer[3] == before.layer[3] : clean.layer.count == 6)
      clearPlans(keepingTerrain: keep)
      undo()
      precondition(d.layer == before.layer && regions[0].requirements == "测试接驳")
    }
#if os(macOS)
    try! JSONEncoder().encode(current()).write(to:URL(fileURLWithPath:"Junction-03.json"))
#endif
  }
#if os(iOS)
  func runChecks(){
    if !CommandLine.arguments.contains("--test"){return}
    DispatchQueue.main.asyncAfter(deadline:.now()+1){
     self.verifyEditing();self.verifyLake();self.verifyRoads()
     self.restore(Draft());self.verifyEditing()
     self.showMenu=false
     try! JSONEncoder().encode(self.current()).write(to:FileManager.default.urls(for:.documentDirectory,in:.userDomainMask)[0].appendingPathComponent("verified.json"))
    }
  }
#endif

  func fly() {
    flying.toggle()
    outline.isHidden = flying; if flying{pins=[]}
    if !flying {
      cam.removeAllActions()
      cameraPose()
      return
    }
    let start = angle
    cam.runAction(
      .repeatForever(
        .customAction(duration: 24) { [weak self] _, t in
          guard let s = self, s.flying else { return }
          s.angle = start + t * CGFloat.pi / 12
          s.cameraPose()
        }))
  }
  func decode(_ data: Data) throws -> Draft {
    let coder = JSONDecoder()
    let a: Draft
    if let modern = try? coder.decode(Draft.self, from: data) {
      a = modern
    } else {
      a = try coder.decode(Legacy.self, from: data).convert()
    }
    let rs=a.regions ?? []
    guard rs.count<=4096, Set(rs.map{$0.id}).count==rs.count,
      rs.allSatisfy({r in (6...8192).contains(r.polygonXZ.count) && r.polygonXZ.count%2==0 && r.polygonXZ.allSatisfy{abs($0)<=24576} && abs(r.centerX)<=24576 && abs(r.centerZ)<=24576 && r.radius>=0 && r.radius<80000 && r.areaM2>=0}),
      a.poly.count <= 8192, a.poly.count % 2 == 0, a.poly.allSatisfy({ abs($0) <= 24576 }),
      abs(a.cx) <= 24576, abs(a.cz) <= 24576, (48...78000).contains(a.distance),
      (0...2).contains(a.density), (0...2).contains(a.style), valid(a.layer, a.layer.count)
    else { throw CocoaError(.fileReadCorruptFile) }
    return a
  }
#if os(macOS)
  func file(_ write: Bool) {
    let panel: NSSavePanel = write ? NSSavePanel() : NSOpenPanel()
    panel.nameFieldStringValue = "SkyArc-规划.json"
    guard panel.runModal() == .OK, let url = panel.url else { return }
    do {
      if write {
        try JSONEncoder().encode(current()).write(to: url, options: .atomic)
      } else {
        let a = try decode(Data(contentsOf: url))
        saveUndo()
        restore(a)
      }
      msg = url.lastPathComponent
    } catch { msg = error.localizedDescription }
  }
  func testFlight(_ args: [String] = []) throws {
    _ = change(5, [Float(target.x), Float(target.z)])
    let path = FileManager.default.temporaryDirectory.appendingPathComponent(
      "skyarc-" + UUID().uuidString + ".layer")
    try d.layer.withUnsafeBytes { try Data($0).write(to: path, options: .atomic) }
    let p = Process()
    let engine = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/sky-arc")
    p.executableURL = FileManager.default.isExecutableFile(atPath: engine.path)
      ? engine : Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers/sky-arc")
    p.arguments = ["--studio", path.path, "--live", "--day"] + args
    p.terminationHandler = { [weak self] proc in
      try? FileManager.default.removeItem(at: path)
      DispatchQueue.main.async {
        self?.running = false
        self?.msg = proc.terminationStatus == 0 ? "已返回编辑器" : "试飞异常退出，请检查方案"
      }
    }
    do { try p.run() } catch {
      try? FileManager.default.removeItem(at: path)
      throw error
    }
    process = p
    running = true
    msg = "试飞加载中 · 关闭游戏窗口返回编辑器"
  }
#endif
}
#if os(macOS)
struct StudioViewport: NSViewRepresentable {
  let v: Studio
  func makeNSView(context: Context) -> Studio { v }
  func updateNSView(_ view: Studio, context: Context) {}
}
#else
extension Studio: UIGestureRecognizerDelegate{
 func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer, shouldRecognizeSimultaneouslyWith otherGestureRecognizer:UIGestureRecognizer)->Bool{
   gestureRecognizer.numberOfTouches>=2 && otherGestureRecognizer.numberOfTouches>=2
 }
}
struct StudioViewport:UIViewRepresentable {
 let v:Studio
 func makeUIView(context:Context)->Studio{v}
 func updateUIView(_ view:Studio,context:Context){}
}
struct Transfer:FileDocument{
 static var readableContentTypes:[UTType]{[.json]}
 var data:Data
 init(_ a:Draft){data=(try? JSONEncoder().encode(a)) ?? Data()}
 init(configuration:ReadConfiguration)throws{data=configuration.file.regularFileContents ?? Data()}
 func fileWrapper(configuration:WriteConfiguration)throws->FileWrapper{FileWrapper(regularFileWithContents:data)}
}
#endif

let toolNames=["环视","圈选","抬升","降低","建筑","平移","柔化","整平","湖泊","退水","取高"]
let toolIcons=["rotate.3d","lasso","arrow.up","arrow.down","building.2","hand.draw","wind","equal","water.waves","eraser","eyedropper"]
private let ink=Color(red:0.045,green:0.09,blue:0.125)
struct Panel:View{
 @ObservedObject var s:Studio
#if os(iOS)
 let exitTitle: String
 let close:()->Void
#else
 var close: (() -> Void)? = nil
#endif
 @State var exporting=false; @State var importing=false
 @State var document:TransferPlaceholder?
 @State var tab=0
 @State var deleting=false
 @State private var keepTerrain = false
 func tools(_ ids:[Int])->some View{
   HStack(spacing:5){
     ForEach(ids,id:\.self){i in
       Button{ s.mode=i; s.msg=i==1 ? "连续拖动圈选，抬手后填写要求" : toolNames[i];if i==1{tab=0};if i==4{
#if os(macOS)
            tab=3
#else
            tab=2
#endif
          } }label:{
          VStack(spacing:4){Image(systemName:toolIcons[i]);Text(toolNames[i]).font(.caption)}
          .frame(maxWidth:.infinity,minHeight:44)
          .background(s.mode==i ? Color.mint:Color.white.opacity(0.08),in:RoundedRectangle(cornerRadius:8))
          .foregroundStyle(s.mode==i ? ink : Color.white)
       }.buttonStyle(.plain).accessibilityLabel(toolNames[i])
     }
   }
 }
 var map:some View{
    ZStack{
       StudioViewport(v:s)
       ZStack{
          Image(systemName:"plus").font(.system(size:21,weight:.light)).shadow(radius:2)
          ForEach(s.pins.indices,id:\.self){j in
             let p=s.pins[j]
             Text("\(p.0+1)").bold().font(.caption).padding(6).background(s.active==p.0 ? Color.mint:Color.orange,in:Circle()).foregroundStyle(ink).position(p.1)
          }
       }.allowsHitTesting(false).clipped()
    }
 }
 var location:some View{
    HStack{
       Menu{ForEach(s.places.indices,id:\.self){i in Button(s.places[i].0){s.go(i)}}}label:{Label("定位",systemImage:"scope")}
       Button("全图"){s.whole()}
       Spacer()
       Button{ s.undo() }label:{Label("撤销",systemImage:"arrow.uturn.backward")}
    }
 }
 var regions:some View{
   VStack(alignment:.leading,spacing:10){
     HStack{
       Text("区域清单 · \(s.regions.count)").font(.headline)
       Spacer()
       Button("继续圈选"){s.mode=1;s.showMenu=false}
     }
     if s.regions.isEmpty{Text("拖动圈出多处地块，可单独命名和写要求。只做标记也可以导出，无需自动规划。").foregroundStyle(.secondary)}
     else{
       ScrollView{
         VStack(spacing:4){
          ForEach(Array(s.regions.enumerated()),id:\.element.id){i,r in
           Button{ s.choose(r.id) }label:{
            HStack{Text("\(i+1)").monospacedDigit();Text(r.name).lineLimit(1);Spacer();Image(systemName:r.requirements.isEmpty ? "square.and.pencil":"checkmark.circle.fill")}
             .padding(8).background(r.id==s.selected ? Color.mint.opacity(0.18):Color.white.opacity(0.05),in:RoundedRectangle(cornerRadius:6))
           }.buttonStyle(.plain)
          }
         }
       }.frame(height:min(128,CGFloat(s.regions.count)*42))
     }
     if let i=s.active{
       let r=s.regions[i]
       Text(String(format:"%@  ·  %.2f ha",r.district,r.areaM2/10000)).foregroundStyle(.mint).font(.caption)
       Text("X \(Int(r.centerX))   Z \(Int(r.centerZ))   ·   \(r.polygonXZ.count/2) 个边界点").font(.caption.monospaced())
       TextField("区域名称",text:binding(r.id,\Region.name)).textFieldStyle(.roundedBorder)
       Text("这个区域的要求").font(.subheadline.bold())
       TextEditor(text:binding(r.id,\Region.requirements)).accessibilityIdentifier("RegionNotes").font(.body).frame(minHeight:88).padding(5).background(Color.white.opacity(0.05),in:RoundedRectangle(cornerRadius:7))
       HStack{Button("定位到区域"){s.choose(r.id);s.showMenu=false};Spacer();Button("删除标记",role:.destructive){deleting=true}}
       .confirmationDialog("仅删除选中的标记及其要求？",isPresented:$deleting){Button("删除标记",role:.destructive){s.removeRegion()}}
     }
     Divider()
     HStack{Button("西湾示例"){s.sample()};Button("南湾沿岸"){s.coastSample()}}
   }
 }
 func binding(_ id:UUID,_ key:WritableKeyPath<Region,String>)->Binding<String>{
   Binding(get:{s.regions.first{$0.id==id}?[keyPath:key] ?? ""},set:{v in
     if let i=s.regions.firstIndex(where:{$0.id==id}){s.regions[i][keyPath:key]=v;s.backup()}
   })
 }
 var brushes:some View{
   VStack(alignment:.leading,spacing:10){
     tools([2,3,6]);tools([7,8,9])
     Text("半径   \(Int(s.radius)) m").monospacedDigit()
     Slider(value:$s.radius,in:32...800,step:8)
     Text((s.mode==8 ? "湖深" : "力度")+"   \(Int(s.power))"+([2,3,8].contains(s.mode) ? " m":""))
     Slider(value:$s.power,in:1...([6,7].contains(s.mode) ? 10:100),step:1)
     HStack{
        Text("目标海拔")
        TextField("米",value:$s.level,format:.number).textFieldStyle(.roundedBorder).frame(width:76)
        Text("m")
        Button("取高"){s.previousMode=s.mode;s.mode=10;s.msg="点地面读取海拔";s.showMenu=false}
     }
     Button("使用旋转中心高度"){s.level=Double(s.target.y.rounded())}
     Text("整平按目标海拔削填，柔化保留起伏。湖泊按指定海拔挖出湖床并生成水面。退水只移除自绘水面，恢复原地形请撤销。").font(.callout).foregroundStyle(.secondary)
     Text("水位需高于当地原水面。建议先取高，再降低几米。").font(.caption).foregroundStyle(.mint)
   }
 }
 var planning:some View{
   VStack(alignment:.leading,spacing:12){
     Text(s.active.map{s.regions[$0].name} ?? "请先圈选").font(.headline)
     Picker("密度",selection:$s.density){Text("疏").tag(0);Text("中").tag(1);Text("密").tag(2)}.pickerStyle(.segmented)
     Picker("建筑",selection:$s.style){Text("低层村落").tag(0);Text("滨海小镇").tag(1);Text("高层街区").tag(2)}
     Toggle("自动接驳附近道路",isOn:$s.autoLink)
     Text("接驳支路可延伸至圈选范围外，避开水域和陡坡。其余建筑与道路留在圈内。").font(.callout).foregroundStyle(.secondary)
     Button{ s.plan() }label:{Text("自动规划并整合地形").frame(maxWidth:.infinity)}.buttonStyle(.borderedProminent).disabled(s.active==nil)
     Button("为已有方案寻找接驳"){let old=s.current();if s.change(12,[0,0]){s.history.append(old);s.rebuild();s.msg="接驳完成"}else{s.msg="附近没有可安全接入的新道路"}}
     Text("\(s.count) 栋   ·   \(s.roads) 条路   ·   \(s.links) 处接驳").font(.callout.monospacedDigit())
     Button(s.flying ? "停止环飞":"环飞预览"){s.fly();s.showMenu=false}
     Divider()
     Toggle("保留地形与水域修改", isOn: $keepTerrain)
     Button(role: .destructive) {
       s.clearPlans(keepingTerrain: keepTerrain)
     } label: {
       Label("清除全部规划", systemImage: "eraser").frame(maxWidth: .infinity)
     }.buttonStyle(.bordered).accessibilityIdentifier("ClearAllPlans")
       .disabled(!s.canClearPlans(keepingTerrain: keepTerrain))
     Text(keepTerrain
       ? "清除所有区域的要求、建筑、道路和接驳。保留圈选、名称、地形和水域，可撤销。"
       : "清除所有区域的要求、建筑、道路、接驳和地形水域修改。保留圈选和名称，可撤销。")
       .font(.caption).foregroundStyle(.secondary)
   }
 }
 var panel:some View{
    VStack(alignment:.leading,spacing:10){
      HStack{
        Text("SKYARC   /   STUDIO").font(.caption.monospaced().bold()).foregroundStyle(.mint)
        Spacer()
#if os(iOS)
        Button("回到地图"){s.showMenu=false}
#else
        if let close { Button("返回开始菜单",action:close) }
#endif
      }
#if os(macOS)
      location
      Text(s.status).font(.caption.monospaced()).foregroundStyle(.secondary)
      tools([0,5,1,4])
      Text("双指平移 · 捏合缩放 · 双指旋转\n环视时单击重定中心，拖动旋转。编辑中可按住 Option 点地面。").font(.callout).foregroundStyle(.secondary)
#else

#endif
      Picker("",selection:$tab){
        Text("区域").tag(0);Text("笔刷").tag(1);Text("规划").tag(2)
#if os(macOS)
        Text("资产").tag(3)
#endif
      }.labelsHidden().pickerStyle(.segmented)
#if os(macOS)
      .onChange(of: tab) { value in
        if value == 3 { s.mode=4; s.msg="选好建筑和朝向后，点地图放置" }
        else if s.mode==4 { s.mode=0 }
      }
#endif
      ScrollView{VStack(alignment:.leading){
#if os(iOS)
        location
        Text(s.status).font(.caption.monospaced()).foregroundStyle(.secondary)
        tools([0,5,1,4])
        Text("单指编辑，双指平移、捏合或旋转。环视时点按重定中心。").font(.caption).foregroundStyle(.secondary)
        Divider()
#endif
#if os(macOS)
        if tab==3 {
          VStack(alignment:.leading,spacing:12) {
            Text("建筑模型").font(.headline)
            Picker("模型",selection:$s.assetID) {
              ForEach(Studio.assets.indices,id: \.self) { i in Text(Studio.assets[i]).tag(i) }
            }.labelsHidden()
            HStack { Text("朝向"); Spacer(); Text("\(Int(s.assetHeading))°").monospacedDigit() }
            Slider(value:$s.assetHeading,in:0...355,step:5)
            Button("放到地图中心") { s.mode=4; s.beginAt(s.target); s.finishStroke() }
            Text("单击地图放置。使用撤销可移除上一次放置，保存 JSON 可保留全部改动。").foregroundStyle(.secondary)
            Text("方案内共 \(s.count) 栋建筑").foregroundStyle(.mint)
          }
        }
#endif
        if tab==0{regions}else if tab==1{brushes}else if tab==2{planning}}.frame(maxWidth:.infinity,alignment:.leading).padding(.vertical,6)}
      Divider()
      Text(s.msg).font(.callout).foregroundStyle(.mint).lineLimit(2)
      HStack{
#if os(macOS)
         Button("打开"){s.file(false)}
         Button("保存 JSON"){s.file(true)}.keyboardShortcut("s")
         Spacer()
         Button(s.running ? "试飞中":"进入游戏试飞"){do{try s.testFlight()}catch{s.msg=error.localizedDescription}}.buttonStyle(.borderedProminent).disabled(s.running)
#else
         Button("打开 JSON"){importing=true}
         Spacer()
         Button("导出全部 JSON"){document=Transfer(s.current());exporting=true}.buttonStyle(.borderedProminent)
#endif
      }
    }.padding(16).background(ink).onChange(of:s.mode){m in if m==1{tab=0};if s.isBrush{tab=1};if [6,7].contains(m){s.power=min(10,s.power)}}
 }
 var body:some View{
#if os(macOS)
   HStack(spacing:0){panel.frame(width:328);map.frame(minWidth:545,minHeight:620)}.tint(.mint).preferredColorScheme(.dark)
#else
   ZStack(alignment:.top){
     map.ignoresSafeArea()
     VStack{
       HStack{Button{ s.showMenu=true }label:{Label("编辑",systemImage:"slider.horizontal.3")}.accessibilityIdentifier("StudioTools");Spacer();Button(exitTitle){s.backup(immediate:true);close()}.accessibilityIdentifier("StudioExit");Spacer();Button("全图"){s.whole()};Button("撤销"){s.undo()}}.padding(10).background(ink.opacity(0.94),in:Capsule())
       Spacer()
       VStack(spacing:6){
         Text(s.msg).font(.caption).lineLimit(2)
         HStack{tools([0,5,1,s.isBrush ? s.mode:2]);Button("笔刷"){tab=1;s.showMenu=true}}
       }.padding(9).background(ink.opacity(0.93),in:RoundedRectangle(cornerRadius:18))
     }.frame(maxWidth:450).padding(.horizontal,12)
   }.sheet(isPresented:$s.showMenu){
     panel.presentationDetents([.large]).presentationDragIndicator(.visible)
     .fileExporter(isPresented:$exporting,document:document,contentType:.json,defaultFilename:"SkyArc-区域方案"){r in if case .success=r{s.msg="全部区域已导出"}else{s.msg="未导出文件"}}
     .fileImporter(isPresented:$importing,allowedContentTypes:[.json]){r in
        do{let url=try r.get();let access=url.startAccessingSecurityScopedResource();defer{if access{url.stopAccessingSecurityScopedResource()}}
           let a=try s.decode(Data(contentsOf:url));s.saveUndo();s.restore(a);s.msg="已读取 \(s.regions.count) 个区域";tab=0
        }catch{s.msg=error.localizedDescription}
     }
   }.tint(.mint).preferredColorScheme(.dark)
#endif
 }
}
#if os(iOS)
typealias TransferPlaceholder=Transfer
struct StudioScreen:View{
 var exitTitle = "返回飞行"
 let close:()->Void
 @StateObject private var studio=Studio(frame:UIScreen.main.bounds)
 @Environment(\.scenePhase) var phase
 var body:some View{
   Panel(s:studio,exitTitle:exitTitle,close:close).onAppear{studio.resumeDraft();studio.runChecks()}.onChange(of:phase){v in if v != .active{studio.backup(immediate:true)}}
 }
}
#else
typealias TransferPlaceholder=Data
#endif


#endif
