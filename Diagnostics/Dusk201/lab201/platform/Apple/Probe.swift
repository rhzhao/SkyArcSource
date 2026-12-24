import simd
import SkyArcHost

@main enum Probe {
    static func main() {
        precondition(MemoryLayout<ArcFrame>.size == 52 && MemoryLayout<ArcEye>.size == 208)
        for (scene,profile) in [(0,0),(1,1),(3,1),(3,2)] {
            let count = arc_begin(UInt32(scene),UInt32(profile))
            precondition(count > 0)
            var digest: UInt64 = 14695981039346656037
            var last = ArcFrame()
            for step in 1...count {
                let f = arc_tick(ArcControls())
                precondition(f.tick == step && f.speed.isFinite && f.clearance.isFinite)
                withUnsafeBytes(of:f) { for b in $0 { digest = (digest ^ UInt64(b)) &* 1099511628211 } }
                // Synthetic moving head and distinct off-centre lenses for the ABI check.
                let a = Float(step) * 0.002
                let head = simd_float4x4(simd_quatf(angle:0.38*sin(a),axis:SIMD3(0,1,0)))
                let eye: (Float) -> Seat = { side in
                    var pose = matrix_identity_float4x4
                    pose.columns.3.x = side * 0.032
                    let proj = simd_float4x4(columns:(SIMD4(1,0,0,0), SIMD4(0,1.3,0,0), SIMD4(side*0.08,0,0,-1), SIMD4(0,0,0.025,0)))
                    return Seat(snapshot:f,seatFromHead:head,headFromEye:pose,projection:proj)!
                }
                let left=eye(-1), right=eye(1)
                precondition(abs(simd_distance(left.origin,right.origin)-0.064)<0.000004)
                precondition(left.viewProjection.columns.3.z.isFinite && right.viewProjection.columns.3.z.isFinite)
                last = f
                if f.end != 0 {break}
            }
            precondition(scene == 3 ? last.end == 5 : last.end == 0 && last.tick == count)
            print("scene=\(scene),profile=\(profile),ticks=\(last.tick),end=\(last.end),fnv64=\(String(digest,radix:16))")
            arc_close()
        }
    }
}
