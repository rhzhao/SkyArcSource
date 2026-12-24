from pathlib import Path
p=Path('App/Terrain.swift')
s=p.read_text().replace('    private let layouts:', '''    private let crowns: MTLBuffer
    private let crownIndexCount: Int
    private var groves = [V4]()
    private let layouts:''')
s=s.replace('        heights = device.makeBuffer','''        // Reuse one two-tier crown topology for all visible patches.
        // Placement is evaluated on the GPU against the existing height cache.
        var ids = [UInt16]()
        for cell in 0..<1024 {
            for layer in [0,6] {
                let k = UInt16(cell*12+layer)
                for j in 0..<5 {
                    ids += [k+5, k+UInt16(j), k+UInt16((j+1)%5)]
                }
            }
        }
        crownIndexCount = ids.count
        crowns = device.makeBuffer(bytes:ids,length:ids.count*2)!
        groves.reserveCapacity(32)
        heights = device.makeBuffer''')
s=s.replace('        for case let p? in patches {','''        groves.removeAll(keepingCapacity:true)
        for case let p? in patches {''').replace('            groups[level].append(V4(o.x,o.y,Float(p.tile.slot*Tile.stride),0))','''            let batch = V4(o.x,o.y,Float(p.tile.slot*Tile.stride),0)
            groups[level].append(batch)
            if level==0 && p.high>12 && p.low<990 { groves.append(batch) }''')
s=s.rstrip()[:-1]+'''
    func drawTrees(_ encoder:MTLRenderCommandEncoder) {
        guard !groves.isEmpty else { return }
        groves.withUnsafeBufferPointer { list in
            encoder.setVertexBytes(list.baseAddress!,length:list.count*16,index:3)
            encoder.drawIndexedPrimitives(type:.triangle,indexCount:crownIndexCount,indexType:.uint16,
                indexBuffer:cro​wns,indexBufferOffset:0,instanceCount:list.count)
        }
    }
}
'''.replace('\u200b','')
p.write_text(s)
p=Path('App/Engine.swift')
s=p.read_text().replace('        let limit = game.mode','''        uniforms(6)
        terrain.drawTrees(enc)
        let limit = game.mode''')
p.write_text(s)
p=Path('App/Scene.msl')
s=p.read_text().replace('vertex Raster scene','float hash21(float2 p);\nvertex Raster scene')
s=s.replace('    if (o.mode == 1) {','''    if (o.mode == 6) {
        // One jittered candidate per cell. Match the diagonal of LOD 0,
        // then taper to zero before the terrain changes resolution.
        float4 tile = patches[instance];
        uint cell = id/12, j = id%6;
        float2 corner = tile.xy + float2(cell%32,cell/32)*32.;
        float seed = hash21(corner*.03125);
        float2 offset = .08+.84*float2(seed,hash21(corner.yx+17.));
        float2 base = corner+offset*32.;
        uint k = uint(tile.z)+(cell/32)*33+cell%32;
        float4 h = float4(heights[k],heights[k+1],heights[k+33],heights[k+34])*(1./16.);
        float height = offset.x+offset.y < 1. ?
            h.x + dot(offset,h.yz-h.x) : h.w + dot(1.-offset,h.zy-h.w);
        float3 foot = float3(base.x,height,base.y);
        float fade = 1.-smoothstep(935.,1420.,distance(u.eye.xyz,foot));
        float variance = hash21(corner+231.);
        if (height<11. || height>975. || fade<=0. || (base.x>3300. && base.y>4000.) ||
            max(max(h.x,h.y),max(h.z,h.w))-min(min(h.x,h.y),min(h.z,h.w))>25. ||
            variance<.23+.15*sin(base.x*.028+base.y*.015)) {
            o.position=float4(2,2,2,1); o.world=foot; o.color=0; return o;
        }
        float tree = (6.+11.*variance)*fade;
        bool high = id%12>=6;
        float a = float(j)*1.256637+seed*6.28;
        float radius = tree*(high?.245:.33);
        float rise = j==5 ? (high?1.:.735) : (high?.36:-.08);
        p = foot+float3(0,rise*tree,0);
        if (j!=5) p.xz += float2(cos(a),sin(a))*radius;
        o.color = mix(float3(.035,.104,.074),float3(.25,.367,.145),seed*.72);
        o.color *= (high?1.08:.79)*(j==5?1.31:.85);
    } else if (o.mode == 1) {''')
s=s.replace('        } else if (in.mode == 2) {','''        } else if (in.mode==6) {
            rgb = in.color*tint*(.57+.51*direct+.15*overcast);
        } else if (in.mode == 2) {''')
s=s.replace('lit = visibility(d,sun,direct,shadow);','''lit = visibility(d+n*(in.mode==4 ? 0. : .054*(1.-direct)),sun,direct,shadow);''')
s=s.replace('(.016+.055*(1.-cosine))/128.', '(.012+.055*(1.-cosine))/128.')
s=s.replace('float grit = noise(uv*6.);','''float grit = noise(uv*9.);
                    float pebble = hash21(floor(uv*58.));
                    float rubber = noise(uv*float2(11.2,.42));''')
s=s.replace('(.22,1.7,track))*smoothstep(.24,.95,wear);','(.22,1.7,track))*smoothstep(.24,.95,.55*wear+.45*rubber);')
s=s.replace('.35*(grit-.5)*nearFade;', '(.18*(grit-.5)+.14*(pebble-.5))*nearFade;')
s=s.replace('                    float ao = length(local/float2(4.,9.));','''                    float ao = length(local/float2(4.,9.));
                    float wheels = min(length(local-float2(0,4.65)),
                                       length(float2(abs(local.x)-1.87,local.y+2.35)));
                    rgb *= 1.-.68*(1.-smoothstep(.10,.62,wheels))*(1.-smoothstep(7.,7.6,u.position.y));''')
s=s.replace('float3 clearcoat = env;', 'float3 clearcoat = env;').replace('1.-.31*line-.38*rivet','1.-.25*line-.29*rivet')
s=s.replace('if (p.y < .035)', 'if (p.y < .83)').replace('abs(p.y-.74-.35','abs(p.y-1.47-.35')
p.write_text(s)
