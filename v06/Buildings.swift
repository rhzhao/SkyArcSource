import Cocoa
import SceneKit
import SwiftUI

struct BuildingEdit: Codable, Equatable {
    var dx:Float=0, dz:Float=0, dy:Float=0, angle:Float=0, scale:Float=1
    var finish=0
    var width:Float?,depth:Float?,floors:Int?,model:Int?
    var shapeOK:Bool {
        guard [width,depth].allSatisfy({$0.map{(6...120).contains($0)} ?? true}) else{return false}
        if let m=model{return (0...8).contains(m) && (1...(m==6 ? 6:60)).contains(floors ?? 0) && width != nil && depth != nil && scale==1}
        return floors==nil
    }
    func height(_ b:Building)->Float {
        if let m=model,let f=floors{return Float(f)*([3.15,3.15,3.95,3.7,3.45,4.3,5.5,2.96,3.15] as [Float])[m]}
        return b.h*scale
    }
    var valid:Bool { shapeOK && abs(dx)<=5000 && abs(dz)<=5000 && abs(dy)<=5000 && abs(angle)<=7 && (0.25...3).contains(scale) && (0...5).contains(finish) }
}
struct Building {
    let id:Int, key:String, kind:Int
    let x:Float,z:Float,y:Float,h:Float,w:Float,d:Float
    static let types=["全部","木屋 / 公寓","住宅街区","高楼","商铺","方案新增"]
    static let all:[Int:Building]={
        let url=Bundle.main.url(forResource:"sites05",withExtension:"csv")!
        let text=try! String(contentsOf:url,encoding:.utf8)
        var result=[Int:Building]()
        for row in text.split(separator:"\n"){
            let a=row.split(separator:",")
            let i=Int(a[0])!, low=Float(a[5])!
            result[i]=Building(id:i,key:String(a[1]),kind:Int(a[2])!,x:Float(a[3])!,z:Float(a[4])!,y:low,h:Float(a[6])!-low,w:Float(a[7])!,d:Float(a[8])!)
        }
        return result
    }()
    static let byKey=Dictionary(uniqueKeysWithValues:all.values.map{($0.key,$0)})
    func inside(_ poly:[Float],_ e:BuildingEdit)->Bool{
        guard poly.count>=6 else{return false}
        let u=x+e.dx,v=z+e.dz
        var j=poly.count-2,hit=false
        for i in stride(from:0,to:poly.count,by:2){
            if (poly[i+1]>v) != (poly[j+1]>v) && u < (poly[j]-poly[i])*(v-poly[i+1])/(poly[j+1]-poly[i+1])+poly[i]{hit.toggle()}
            j=i
        }
        return hit
    }
}
extension Studio {
    static func newLots(_ layer:[Float])->[Int:Building]{
        guard layer[4]>0,preview(layer,layer.count,0,0,0,5,receive) else{return [:]}
        var result=[Int:Building]()
        for j in stride(from:0,to:packet.count,by:6){
            let i=10000+j/6
            result[i]=Building(id:i,key:"draft-\(i)",kind:5,x:packet[j],z:packet[j+1],y:packet[j+2],h:packet[j+3],w:packet[j+4],d:packet[j+5])
        }
        return result
    }
    func building(_ id:Int)->Building?{Building.all[id] ?? lots[id]}
    func state(_ b:Building)->BuildingEdit{d.changes?[b.key] ?? BuildingEdit()}
    func flightLayer()->[Float]{
        var data=d.layer
        guard let edits=d.changes,!edits.isEmpty else{return data}
        let extra=Self.newLots(data)
        let index=Dictionary(uniqueKeysWithValues:extra.values.map{($0.key,$0)})
        data += [49006,Float(edits.count)]
        for k in edits.keys.sorted(){
            guard let b=Building.byKey[k] ?? index[k],let e=edits[k] else{continue}
            data += [Float(b.id),b.x,b.y,b.z,e.dx,e.dy,e.dz,e.angle,e.scale,Float(e.finish)]
            let w=e.width ?? b.w, d=e.depth ?? b.d
            data += [w,d,w/max(0.001,b.w),d/max(0.001,b.d),Float((e.model ?? -1)+1),Float(e.floors ?? 1)]
        }
        return data
    }
    func buildingHit(_ pt:CGPoint)->(Int,V)?{
        let list=hitTest(pt,options:[.searchMode:SCNHitTestSearchMode.all.rawValue,.backFaceCulling:false])
        for hit in list.sorted(by:{projectPoint($0.worldCoordinates).z < projectPoint($1.worldCoordinates).z}){
            if hit.node===terrain {break}
            guard let ids=hits[ObjectIdentifier(hit.node)],ids.indices.contains(hit.faceIndex) else{continue}
            let i=Int(ids[hit.faceIndex])
            guard building(i) != nil else{break}
            return (i,hit.worldCoordinates)
        }
        return nil
    }
    func selectBuilding(_ pt:CGPoint,more:Bool){
        if let (i,_)=buildingHit(pt),let b=building(i){
            if more {if !chosen.insert(i).inserted {chosen.remove(i)}}else{chosen=[i]}
            msg="\(Building.types[b.kind]) · \(b.key)"
            return
        }
        if !more{chosen=[]}
        msg="请点建筑墙面或屋顶 · 地标和设施受保护"
    }
    func selectBox(_ rect:CGRect,more:Bool){
        var found=Set<Int>()
        for b in Array(Building.all.values)+Array(lots.values) where category==0 || b.kind==category {
            let e=state(b)
            if e.finish==5 && !showRemoved {continue}
            // A new camera pose may not yet be published by the Metal renderer.
            let v=cam.convertPosition(V(b.x+e.dx,b.y+e.dy+e.height(b)/2,b.z+e.dz),from:nil)
            guard v.z < -0.45 else{continue}
            let f=bounds.height/(2*tan((cam.camera?.fieldOfView ?? 49)*CGFloat.pi/360))
            let point=CGPoint(x:bounds.midX-f*v.x/v.z,y:bounds.midY-f*v.y/v.z)
            if rect.contains(point){found.insert(b.id)}
        }
        chosen=more ? chosen.union(found):found
        msg="框选按楼体中心判断 · 共 \(chosen.count) 栋"
    }
    func selectArea(){
        guard d.poly.count>=6 else{msg="请先圈选区域";return}
        mode=11
        let all=Array(Building.all.values)+Array(lots.values)
        let poly=d.poly
        chosen=Set(all.compactMap{ b ->Int? in
            if category != 0 && category != b.kind{return nil}
            let e=state(b)
            if e.finish==5 && !showRemoved{return nil}
            return b.inside(poly,e) ? b.id:nil
        })
        msg="圈内选中 \(chosen.count) 栋 · 按建筑中心判断"
    }
    func highlight(){
        glow.geometry=nil
        guard !chosen.isEmpty else{return}
        var points=[V](),indices=[Int32]()
        for id in chosen {
            guard let b=building(id) else{continue}
            let e=state(b), start=Int32(points.count)
            let co=cos(e.angle),si=sin(e.angle)
            let w=e.width ?? b.w,d=e.depth ?? b.d
            for y in [b.y+e.dy,b.y+e.dy+e.height(b)+0.6]{
                for (u,v) in [(-w,-d),(w,-d),(w,d),(-w,d)]{
                    points.append(V(b.x+e.dx+(u*co-v*si)*0.51,y,b.z+e.dz+(u*si+v*co)*0.51))
                }
            }
            for j:Int32 in 0..<4 {
                let a=start+j,k=start+(j+1)%4
                indices += [a,k,a+4,k+4,a,a+4]
            }
        }
        guard !points.isEmpty else{return}
        let g=SCNGeometry(sources:[SCNGeometrySource(vertices:points)],elements:[SCNGeometryElement(indices:indices,primitiveType:.line)])
        let mat=SCNMaterial();mat.lightingModel = .constant;mat.diffuse.contents=rgb(0x42ffce)
        mat.readsFromDepthBuffer=false;mat.writesToDepthBuffer=false;g.materials=[mat]
        glow.geometry=g;glow.renderingOrder=110
    }
    func applyBuildings(_ action:String,_ update:(Building,inout BuildingEdit)->Void){
        var edits=d.changes ?? [:],n=0
        for i in chosen {
            guard let b=building(i) else{continue}
            var e=state(b)
            update(b,&e)
            guard e.valid,abs(b.x+e.dx)<24576,abs(b.z+e.dz)<24576 else{msg="调整越界，未应用";return}
            if e != state(b){n+=1}
            edits[b.key]=e==BuildingEdit() ? nil:e
        }
        guard n>0 else{msg="没有需要调整的建筑";return}
        let previous=d.changes
        d.changes=edits
        let layer=flightLayer()
        guard valid(layer,layer.count) else{d.changes=previous;msg="方案数据超出限制";return}
        d.changes=previous
        saveUndo()
        d.changes=edits
        geometry(base,1);geometry(features,2)
        let visible=Set((hits[ObjectIdentifier(features)] ?? []).map{Int($0)})
        if chosen.contains(where:{i in
            guard let b=building(i) else{return false}
            let e=state(b)
            return e.model != nil && e.finish != 5 && !visible.contains(i)
        }){
            d.changes=previous;_ = history.popLast()
            geometry(base,1);geometry(features,2);highlight()
            msg="地基跨入水域，已撤回，请缩小尺寸或移动"
            return
        }
        highlight();backup()
        msg="\(action) · \(n) 栋，已记入草稿"
        objectWillChange.send()
    }
    func moveBuildings(_ dx:Float,_ dz:Float){
        let group=chosen.compactMap(building)
        // Reject the complete operation if any new centre enters water or leaves the map.
        for b in group {
            let e=state(b),x=b.x+e.dx+dx,z=b.z+e.dz+dz
            let a=sampleAt(x,z)
            if a[0]<=a[1]+0.25 || abs(x)>24575 || abs(z)>24575 {msg="目标有水域或超出地图，未移动";return}
        }
        applyBuildings("平移"){b,e in
            e.dx+=dx;e.dz+=dz
            e.dy=self.height(b.x+e.dx,b.z+e.dz)-self.height(b.x,b.z)
        }
    }
    func adjustDensity(_ percent:Int){
        let ids=chosen.filter{ if let b=building($0){return state(b).finish != 5};return false }
        let amount=Int((Double(ids.count)*Double(percent)/100).rounded())
        func rank(_ id:Int)->UInt32 {
            var u=UInt32(id) &* 2654435761
            u=(u ^ (u>>16)) &* 2246822519
            return u ^ (u>>13)
        }
        let removed=Set(ids.sorted{rank($0)<rank($1)}.prefix(amount))
        applyBuildings("疏减"){b,e in if removed.contains(b.id){e.finish=5}}
        chosen.subtract(removed)
    }
}
struct BuildingTools:View {
    @ObservedObject var s:Studio
    @State private var step=2.0
    @State private var turn=15.0
    @State private var scale=100.0
    @State private var finish=1
    @State private var percent=20.0
    @State private var confirm=false
    @State private var removeAll=false
    var body:some View{
        VStack(alignment:.leading,spacing:10){
            HStack{Text("选中 \(s.chosen.count) 栋").font(.headline).foregroundStyle(.mint); Spacer();Button("俯视"){s.elev=1.568;s.angle=0;s.cameraPose()};Button("取消选择"){s.chosen=[]}}
            Text("拖楼移动，空地拖框选。Shift 加选或从楼上拉框，Esc 取消拖动。").font(.callout).foregroundStyle(.secondary)
            if let i=s.active{Text(s.regions[i].name).lineLimit(1).bold()}
            Picker("筛选",selection:$s.category){
                ForEach(Building.types.indices,id:\.self){i in Text(Building.types[i]).tag(i)}
            }
            HStack{
                Button("选中圈内建筑"){s.selectArea()}.buttonStyle(.borderedProminent).disabled(s.active==nil)
                Toggle("含已拆除",isOn:$s.showRemoved)
            }
            if let b=s.chosen.count==1 ? s.building(s.chosen.first!):nil{
                let e=s.state(b)
                Text(String(format:"%@   %.1f × %.1f m   高 %.1f m",Building.types[b.kind],e.width ?? b.w,e.depth ?? b.d,e.height(b))).font(.caption.monospacedDigit())
            }
            Divider()
            ShapeTools(s:s).disabled(s.chosen.isEmpty)
            Group{
                HStack{
                    Text("平移");Picker("",selection:$step){ForEach([0.5,1,2,5,10],id:\.self){i in Text("\(i, specifier:"%g") m").tag(i)}}.labelsHidden().frame(width:78)
                    ForEach(["西","北","南","东"].indices,id:\.self){i in
                        Button(["西","北","南","东"][i]){
                            let d=Float(step)
                            s.moveBuildings([-d,0,0,d][i],[0,-d,d,0][i])
                        }
                    }
                }
                HStack{Text("朝向");Picker("",selection:$turn){ForEach([1.0,5,15,45,90],id:\.self){i in Text("\(Int(i))°").tag(i)}}.labelsHidden().frame(width:78)
                    ForEach([-1,1],id:\.self){sign in Button(sign<0 ? "左转":"右转"){
                        s.applyBuildings("旋转"){_,e in e.angle=(e.angle+Float(sign)*Float(turn)*Float.pi/180).truncatingRemainder(dividingBy:2*Float.pi)}
                    }}
                }
                HStack{Text("原高 \(Int(scale))%").monospacedDigit().frame(width:80,alignment:.leading);Slider(value:$scale,in:50...200,step:5)
                    Button("应用"){s.applyBuildings("调整高度"){_,e in if e.model==nil {e.scale=Float(scale/100)}}}}
                HStack{
                    Picker("外观",selection:$finish){
                        ForEach(["原材质","低反光窗","暖砂岩","冷灰蓝","砖红"].indices,id:\.self){i in Text(["原材质","低反光窗","暖砂岩","冷灰蓝","砖红"][i]).tag(i)}
                    }
                    Button("应用"){s.applyBuildings("更换外观"){_,e in if e.finish != 5 {e.finish=finish}}}
                }
                Divider()
                HStack{
                    Text("疏减 \(Int(percent))%").monospacedDigit().frame(width:80,alignment:.leading)
                    Slider(value:$percent,in:5...100,step:5)
                    Button("疏减"){removeAll=false;confirm=true}
                }
                HStack{
                    Button("拆除所选",role:.destructive){removeAll=true;confirm=true}
                    Button("恢复原状"){s.applyBuildings("恢复"){_,e in e=BuildingEdit()}}
                }
            }.disabled(s.chosen.isEmpty)
            Divider()
            HStack{Text("方案已改 \(s.d.changes?.count ?? 0) 栋").font(.caption.monospacedDigit())
                Spacer();Button("选中全部改动"){s.chosen=Set((Array(Building.all.values)+Array(s.lots.values)).filter{s.d.changes?[$0.key] != nil}.map(\.id))}}
            Text("地标和机场锁定。旋转以各栋中心为轴，高度相对原始模型。移动后请检查道路和邻楼间距。").font(.caption).foregroundStyle(.secondary)
        }.confirmationDialog("对所选未拆建筑疏减 \(removeAll ? 100:Int(percent))%？道路和地形保留。",isPresented:$confirm){
            Button("确认拆除",role:.destructive){s.adjustDensity(removeAll ? 100:Int(percent))}
            Button("取消",role:.cancel){}
        }
    }
}

extension Studio {
    func beginMove(_ id:Int){
        if !chosen.contains(id){chosen=[id]}
        for node in [base,features] {
            guard let g=node.geometry,let ids=hits[ObjectIdentifier(node)],!ids.isEmpty else{continue}
            let el=g.element(at:0)
            guard el.primitiveCount==ids.count, el.bytesPerIndex==4 else{continue}
            var fixed=[UInt32](),mobile=[UInt32]()
            fixed.reserveCapacity(ids.count*3)
            el.data.withUnsafeBytes{buf in
                let ix=buf.bindMemory(to:UInt32.self)
                for (j,i) in ids.enumerated(){
                    let k=j*3
                    if i>0 && chosen.contains(Int(i)){mobile.append(contentsOf:ix[k...k+2])}
                    else{fixed.append(contentsOf:ix[k...k+2])}
                }
            }
            if mobile.isEmpty{continue}
            func subset(_ a:[UInt32])->SCNGeometry{
                let m=SCNGeometry(sources:g.sources,elements:[SCNGeometryElement(indices:a,primitiveType:.triangles)])
                m.materials=g.materials
                return m
            }
            originals.append((node,g))
            node.geometry=fixed.isEmpty ? nil:subset(fixed)
            moving.addChildNode(SCNNode(geometry:subset(mobile)))
        }
        root.rootNode.addChildNode(moving)
    }
    func trackMove(_ a:CGPoint,_ b:CGPoint,_ y:CGFloat){
        let f=bounds.height/(2*tan((cam.camera?.fieldOfView ?? 49)*CGFloat.pi/360))
        func ray(_ p:CGPoint)->V? {
            let v=cam.convertVector(V((p.x-bounds.midX)/f,(p.y-bounds.midY)/f,-1),to:nil)
            guard abs(v.y)>0.001 else{return nil}
            let t=(y-cam.position.y)/v.y
            return t>0 ? V(t*v.x,0,t*v.z):nil
        }
        guard let p=ray(a),let q=ray(b) else{return}
        moving.position=V(q.x-p.x,0,q.z-p.z)
        glow.position=moving.position
        msg=String(format:"东 %.1f m   南 %.1f m  ·  Esc 取消",moving.position.x,moving.position.z)
    }
    func endMove(_ commit:Bool){
        grabbed=nil
        guard !originals.isEmpty else{return}
        let delta=moving.position
        for (node,g) in originals{node.geometry=g}
        originals.removeAll()
        moving.removeFromParentNode()
        for node in moving.childNodes{node.removeFromParentNode()}
        moving.position=SCNVector3Zero;glow.position=SCNVector3Zero
        if commit{moveBuildings(Float(delta.x),Float(delta.z))}else{msg="已取消移动"}
    }
}

struct ShapeTools:View {
    @ObservedObject var s:Studio
    @State var width=18.0
    @State var depth=12.0
    @State var floors=3
    @State var model=0
    let names=["坡顶住宅","浅灰住宅","玻璃写字楼","临街商铺","砂岩公寓","公共建筑","工业厂房","红木住宅","深木住宅"]
    func sync(){
        guard let i=s.chosen.min(),let b=s.building(i) else{return}
        let e=s.state(b)
        width=Double(e.width ?? b.w);depth=Double(e.depth ?? b.d)
        model=e.model ?? [0,0,4,2,3,1][b.kind]
        floors=e.floors ?? max(1,min(60,Int((e.height(b)/3.4).rounded())))
    }
    var body:some View{
        VStack(alignment:.leading,spacing:8){
            HStack{
                Text("长");TextField("米",value:$width,format:.number.precision(.fractionLength(0...2)))
                Text("宽");TextField("米",value:$depth,format:.number.precision(.fractionLength(0...2)))
                Text("m")
                Button("应用尺寸"){s.applyBuildings("调整尺寸"){_,e in e.width=Float(width);e.depth=Float(depth)}}
            }.textFieldStyle(.roundedBorder)
            Picker("重建样式",selection:$model){ForEach(names.indices,id:\.self){i in Text(names[i]).tag(i)}}
            HStack{
                Stepper("层数",value:$floors,in:1...(model==6 ? 6:60))
                TextField("层",value:$floors,format:.number).frame(width:44)
                Spacer()
                Button("按楼层重建"){
                    s.applyBuildings("重建"){_,e in
                        e.model=model;e.floors=floors;e.scale=1;e.width=Float(width);e.depth=Float(depth)
                    }
                }
            }
            Text("长宽 6–120 m，按旋转前包围盒计算。重建替换原立面，层数初值为估算。多选将统一所选尺寸。").font(.caption).foregroundStyle(.secondary)
            Divider()
        }.onAppear{sync()}.onChange(of:s.chosen){_ in sync()}.onChange(of:s.d.changes){_ in sync()}.onChange(of:model){m in if m==6{floors=min(6,floors)}}
    }
}
