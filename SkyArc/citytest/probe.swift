extension CityBuilder {
    func check() -> SIMD4<Int> {
        let p = vertices.map { V3($0.pos.x,$0.pos.y,$0.pos.z) }
        for v in p {
            precondition(v.x>=520 && v.x<=1650 && v.y <= 245 && v.y >= -2 && v.z >= -1860 && v.z <= 420)
            precondition(simd_reduce_min(v-low) >= -0.001 && simd_reduce_min(high-v) >= -0.001)
        }
        for list in indices {
            for k in stride(from:0,to:list.count,by:3) {
                let a = p[Int(list[k])], b = p[Int(list[k+1])], c = p[Int(list[k+2])]
                precondition(simd_length_squared(cross(b-a,c-a))>1e-10)
            }
        }
        let n = Set(vertices).count
        precondition(n<65535)
        return SIMD4<Int>(indices[0].count/3,indices[1].count/3,indices[2].count/3,n*32+indices.flatMap{$0}.count*2)
    }
}
var totals = SIMD4<Int>.zero
for row in stride(from:0,to:13,by:4) {
    for col in [0,3] {
        let b = CityBuilder()
        for j in row..<min(13,row+4) {
            for i in col..<(col+3) { b.block(i,j) }
        }
        print(b.low,b.high,b.check())
        totals &+= b.check()
    }
}
print(totals)
