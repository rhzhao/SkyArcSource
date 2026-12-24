import Foundation
import simd

@main
struct TerrainTests {
    static func main() {
        var counts = [Int]()
        for level in 0...3 {
            let ids = Tile.indices(level:level).map(Int.init)
            precondition(ids.allSatisfy { (0...1088).contains($0) })
            var area = 0
            var lines = [Int:Int]()
            for i in stride(from:0,to:ids.count,by:3) {
                let a = ids[i], b = ids[i+1], c = ids[i+2]
                let twice = (b/33-a/33)*(c%33-a%33)-(c/33-a/33)*(b%33-a%33)
                precondition(twice>0)
                area += twice
                for (u,v) in [(a,b),(b,c),(c,a)] { lines[min(u,v)*2048+max(u,v),default:0] += 1 }
            }
            precondition(area==2*32*32)
            var edges = 0
            for (k,value) in lines {
                if value==2 { continue }
                let a=k/2048,b=k%2048
                let h = (a/33==0 || a/33==32) && b-a==1 && b/33==a/33
                let v = (a%33==0 || a%33==32) && b-a==33
                precondition(value==1 && (h || v))
                edges+=1
            }
            precondition(edges==128)
            counts.append(ids.count/3)
        }
        print("PASS: complete mesh, matching 128 perimeter segments; triangle counts",counts)
        var slots = [Tile?](repeating:nil,count:Tile.capacity), center: Tile?
        var checks = 0
        for z in -13...17 {
            for x in -11...10 {
                let next = Tile(x,z)
                let delta = next.incoming(from:center)
                if let old = center, old.distance(next)==1 { precondition(delta.count==19) }
                for t in delta { slots[t.slot] = t }
                for t in next.incoming(from:nil) { precondition(slots[t.slot]==t); checks+=1 }
                center = next
            }
        }
        precondition(Tile(-1,0).incoming(from:Tile(0,-1)).count==37)
        precondition(Tile(0,0).incoming(from:Tile(0,0)).isEmpty)
        print("PASS: checks across map",checks,"cache bytes",Tile.bytes*Tile.capacity)
        let storage = UnsafeMutablePointer<UInt16>.allocate(capacity:Tile.stride*Tile.capacity)
        defer { storage.deallocate() }
        let origin = Tile(0,-2)
        let initial = origin.incoming(from:nil)
        let begin = ProcessInfo.processInfo.systemUptime
        let patches = initial.map { $0.sample(into:storage.advanced(by:$0.slot*Tile.stride)) }
        let cold = ProcessInfo.processInfo.systemUptime-begin
        for p in patches {
            let base = p.tile.slot*Tile.stride
            let east = Tile(p.tile.x+1,p.tile.z), north = Tile(p.tile.x,p.tile.z+1)
            for i in 0...32 {
                if east.distance(origin) <= Tile.radius {
                    precondition(storage[base+i*33+32]==storage[east.slot*Tile.stride+i*33])
                }
                if north.distance(origin) <= Tile.radius {
                    precondition(storage[base+32*33+i]==storage[north.slot*Tile.stride+i])
                }
            }
        }
        var maxTiles=0, maxTriangles=0
        for yaw in 0..<72 {
            let h = Float(yaw)*Float.pi/36
            let cam = TerrainCamera(eye:V4(10,850,-1610,1),right:V4(cos(h),0,-sin(h),0),
                    up:V4(0,1,0,0),forward:V4(sin(h),0,cos(h),0),aspect:2.18,tangent:0.56)
            let visible = patches.compactMap(cam.level)
            precondition(visible.contains(0) && visible.contains(3))
            maxTiles = max(maxTiles,visible.count)
            maxTriangles = max(maxTriangles,visible.reduce(0){$0+counts[$1]})
        }
        let during = ProcessInfo.processInfo.systemUptime
        for i in 1...50 {
            for t in Tile(i,0).incoming(from:Tile(i-1,0)) {
                _ = t.sample(into:storage.advanced(by:t.slot*Tile.stride))
            }
        }
        let average = (ProcessInfo.processInfo.systemUptime-during)/50
        print(String(format:"Height sampling only: cold %.2f ms, mean strip %.2f ms",cold*1000,average*1000))
        print("PASS: adjacent heights and 72 headings. Peak visible tiles",maxTiles,"peak triangles",maxTriangles)
        var c = Conditions()
        precondition(c.clock(360)==7 && c.clock(180)==19)
        c.toggleCycle(15)
        precondition(c.clock(20)==8 && c.clock(280)==8)
        c.toggleCycle(90)
        precondition(c.clock(105)==9)
        for i in 0...360 {
            let s = Float(i)
            let w = SkyWeather.auto.value(at:s)
            precondition(simd_reduce_min(w)>=0 && simd_reduce_max(w)<=1)
            precondition(c.light(s).w >= 0 && c.light(s).w <= 1)
        }
        print("PASS: clock, freeze, resume, weather interpolation")
    }
}
