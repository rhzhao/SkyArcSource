import Metal
guard let gpu = MTLCreateSystemDefaultDevice() else { fatalError("Missing GPU") }
let city = BayCity(gpu)
let cases: [(V3,Bool)] = [
    (V3(1073,100,-687),true), (V3(1120,40,-640),false),
    (V3(1073,250,-687),false), (V3(1071.833,241,-684.824),true),
    (V3(1071.833,244,-684.824),false), (V3(630,6.3,-1740),true),
    (V3(629,6.3,-1740),false), (V3(1120,5.99,-640),true),
    (V3(1120,6.15,-640),false), (V3(880,33,-1200),true),
    (V3(880,37,-1200),false), (V3(1610,6,320),true),
    (V3(1599.999,20,320),false), (V3(1088,4,-1761),false)
]
for (p,hits) in cases {
    precondition(city.intersects(p)==hits,"Unexpected result at \(p)")
}
print("Passed", cases.count, "city checks")
