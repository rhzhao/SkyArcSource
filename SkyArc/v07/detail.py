from pathlib import Path
p=Path('App/Terrain.swift')
s=p.read_text().replace('all four','all five')
s=s.replace('    let x, z: Int','''    // A separate 5 × 5 sliding window holds 8 m samples on mountain tiles.
    static let nearRadius = 2, nearSide = 5, nearStride = 16642
    static let payload = capacity*bytes + nearSide*nearSide*nearStride*2
    let x, z: Int''')
s=s.replace('    func distance(_ b: Tile)', '''    var nearBase: Int {
        let n = Self.nearSide
        let i = ((z % n + n) % n)*n + ((x % n + n) % n)
        return Self.capacity*Self.stride + i*Self.nearStride
    }
    func distance(_ b: Tile)''')
s=s.replace('incoming(from old: Tile?)','incoming(from old: Tile?, radius:Int = Tile.radius)').replace('-Self.radius...Self.radius','-radius...radius').replace('old.distance(tile) <= Self.radius','old.distance(tile) <= radius')
s=s.replace('    static func indices(level: Int) -> [UInt16] {','''    func sampleNear(into p: UnsafeMutablePointer<UInt16>) {
        let o = origin
        for j in 0...128 {
            let z = o.y + Float(j*8)
            for i in 0...128 {
                let h = groundHeight(o.x+Float(i*8),z)
                p[j*129+i] = UInt16(clamping:Int(h*16+0.5))
            }
        }
        p[16641] = 0
    }

    // Stitch the 126² interior to a perimeter spaced at exactly 32 m. Rotate
    // one strip four ways. Diagonals from the corners meet without T-junctions.
    private static func ridgeIndices() -> [UInt16] {
        var result = [UInt16]()
        result.reserveCapacity(99000)
        func tri(_ i:Int,_ j:Int,_ k:Int) {
            result.append(UInt16(i)); result.append(UInt16(j)); result.append(UInt16(k))
        }
        for j in 1..<127 {
            for i in 1..<127 {
                let a = j*129+i
                tri(a,a+129,a+1)
                tri(a+1,a+129,a+130)
            }
        }
        for (start,along,inward) in [(0,1,129),(128,129,-1),(16640,-1,-129),(16512,-129,1)] {
            for i in Swift.stride(from:0,to:128,by:4) {
                let a = start+i*along, b = a+4*along
                let mid = a+inward+2*along
                tri(a,mid,b)
                for k in max(1,i)..<min(i+4,127) {
                    let inner = start+k*along+inward
                    tri(k<i+2 ? a : b,inner,inner+along)
                }
            }
        }
        return result
    }

    static func indices(level: Int) -> [UInt16] {
        if level==4 { return ridgeIndices() }''')
s=s.replace('    let eye, forward, left, right, top, bottom: V3','''    let eye, forward, left, right, top, bottom: V3
    let visibility, fineLimit: Float
    static func cutoff(rain: Float, mist: Float) -> Float {
        max(2300,8192/(1+0.88*rain+2.56*mist))
    }''').replace('aspect: Float, tangent: Float) {','''aspect: Float, tangent: Float,
         visibility: Float = 8192, economy: Bool = false) {
        self.visibility = visibility
        fineLimit = min(economy ? 680 : 990, visibility*0.22)''')
s=s.replace('''    func level(_ patch: Patch) -> Int? {
        let d = patch.center-eye, e = patch.extent
        func outside(_ n: V3) -> Bool { dot(n,d)+dot(abs(n),e) < -1 }
        if outside(forward) || outside(left) || outside(right) || outside(top) || outside(bottom) { return nil }
        return lod(patch,limit:8192)
    }''','''    func sees(_ center:V3, _ extent:V3) -> Bool {
        let d = center-eye
        func outside(_ n: V3) -> Bool { dot(n,d)+dot(abs(n),extent) < -1 }
        return !outside(forward) && !outside(left) && !outside(right) && !outside(top) && !outside(bottom)
    }

    func level(_ patch: Patch) -> Int? {
        guard sees(patch.center,patch.extent) else { return nil }
        return lod(patch,limit:visibility)
    }''')
s=s.replace('''        if distance < 1500*1500 { return 0 }
        if distance < 3200*3200 { return 1 }
        if distance < 5200*5200 { return 2 }''','''        if patch.high > 760 && distance < fineLimit*fineLimit { return 4 }
        let scale = min(1,0.5+visibility/16384)
        let scaled = distance/(scale*scale)
        if scaled < 1500*1500 { return 0 }
        if scaled < 3200*3200 { return 1 }
        if scaled < 5200*5200 { return 2 }''')
s=s.replace('''    let staging: MTLBuffer
    init(device: MTLDevice, from: Tile?, to: Tile) {
        let tiles = to.incoming(from:from)
        let source = device.makeBuffer(length:tiles.count*Tile.bytes,options:.storageModeShared)!
        let data = source.contents().bindMemory(to:UInt16.self,capacity:tiles.count*Tile.stride)
        var metadata = [Patch]()
        metadata.reserveCapacity(tiles.count)
        for (i,t) in tiles.enumerated() {
            metadata.append(t.sample(into:data.advanced(by:i*Tile.stride)))
        }
        patches = metadata''','''    let staging: MTLBuffer
    let ridges: [Tile]
    init(device: MTLDevice, from: Tile?, to: Tile, previous: [Patch?]) {
        let tiles = to.incoming(from:from)
        let near = to.incoming(from:from,radius:Tile.nearRadius)
        let total = tiles.count*Tile.stride + near.count*Tile.nearStride
        let source = device.makeBuffer(length:total*2,options:.storageModeShared)!
        let data = source.contents().bindMemory(to:UInt16.self,capacity:total)
        var metadata = [Patch]()
        metadata.reserveCapacity(tiles.count)
        var known = previous
        for (i,t) in tiles.enumerated() {
            let patch = t.sample(into:data.advanced(by:i*Tile.stride))
            known[t.slot] = patch
            metadata.append(patch)
        }
        ridges = near.filter { (known[$0.slot]?.high ?? 0)>760 }
        for (i,t) in ridges.enumerated() {
            t.sampleNear(into:data.advanced(by:tiles.count*Tile.stride+i*Tile.nearStride))
        }
        patches = metadata''')
s=s.replace('''    private var groups = Array(repeating:[V4](),count:4)
    private let crowns: MTLBuffer
    private let crownIndexCount: Int
    private var groves = [V4]()''','''    private var groups = Array(repeating:[V4](),count:5)
    private let forest: Forest''')
s=s[:s.index('        // Reuse one two-tier')]+'''        forest = Forest(device)
        heights = device.makeBuffer(length:Tile.payload,options:.storageModePrivate)!
        heights.label = "19 × 19 ground + 5 × 5 near mountain cache"
        layouts = (0...4).map {
'''+s[s.index('            let list = Tile.indices'):]
s=s.replace('            blit.endEncoding()', '''            for (i,t) in strip.ridges.enumerated() {
                let start = strip.patches.count*Tile.bytes+i*Tile.nearStride*2
                blit.copy(from:strip.staging,sourceOffset:start,to:heights,
                          destinationOffset:t.nearBase*2,size:Tile.nearStride*2)
            }
            blit.endEncoding()''')
s=s.replace('[device,inbox]','[device,inbox,patches]').replace('from:old,to:next)','from:old,to:next,previous:patches)').replace('from:center,to:next)','from:center,to:next,previous:patches)')
s=s.replace('        groves.removeAll(keepingCapacity:true)\n','').replace('camera.lod(p,limit:10100)','camera.lod(p,limit:camera.visibility+1908)').replace('            let level: Int','            var level: Int')
s=s.replace('''            let o = p.tile.origin
            let batch = V4(o.x,o.y,Float(p.tile.slot*Tile.stride),0)
            groups[level].append(batch)
            if level==0 && p.high>12 && p.low<990 { groves.append(batch) }''','''            // The spare ring covers the time while the next strip is in flight.
            if level==4 && (center?.distance(p.tile) ?? Int.max)>Tile.nearRadius { level = 0 }
            let o = p.tile.origin
            let batch = V4(o.x,o.y,Float(p.tile.slot*Tile.stride),level==4 ? Float(p.tile.nearBase) : 0)
            groups[level].append(batch)''')
s=s[:s.index('    func drawTrees(')]+'''    func drawTrees(_ encoder:MTLRenderCommandEncoder,camera:TerrainCamera,light:SunRegion? = nil) {
        forest.draw(encoder,patches:patches,camera:camera,light:light,visibility:camera.visibility)
    }
}
'''
p.write_text(s)
p=Path('SkyArc.xcodeproj/project.pbxproj')
s=p.read_text()
for kind in ['C','E']:
    k=kind+'0'*21+'15'
    line=next(i for i in s.splitlines() if i.startswith('  '+k+' = {'))
    s=s.replace(line,line+'\n'+line.replace('015','016').replace('Lighting.swift','City.swift')+'\n'+line.replace('015','017').replace('Lighting.swift','Forest.swift'))
    s=s.replace(k+',',k+','+k[:-1]+'6,'+k[:-1]+'7,')
p.write_text(s)
for f in ['check-streaming.sh','check-render.sh','check-visibility.sh']:
    p=Path(f)
    s=p.read_text().replace('App/Terrain.swift','App/Terrain.swift App/Forest.swift'+(' App/City.swift' if f!='check-visibility.sh' else ''))
    p.write_text(s)
