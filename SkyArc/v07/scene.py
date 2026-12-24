from pathlib import Path
p=Path('App/Scene.msl')
s=p.read_text().replace('float4 closeSun, distantSun, graphics;', 'float4 closeSun, distantSun, graphics, range;')
trees,canopy=Path('.build/forest7.msl').read_text().split('// FRAGMENT')
city=Path('.build/city7.msl').read_text()
s=s.replace('vertex Raster scene(','''// Derivatives use the interior samples of neighbouring slots on both
// sides of a chunk boundary, even when their triangulation differs.
float3 baseNormal(device const ushort *h,int base,uint id) {
    int slot=base/1090, x=slot%19, y=slot/19, k=base+int(id);
    int l=k-(id%33==0 ? (x==0 ? -18 : 1)*1090-31 : 1);
    int r=k+(id%33==32 ? (x==18 ? -18 : 1)*1090-31 : 1);
    int b=k-(id<33 ? (y==0 ? -18 : 1)*19*1090-1023 : 33);
    int t=k+(id>=1056 ? (y==18 ? -18 : 1)*19*1090-1023 : 33);
    return normalize(float3(float(h[l])-float(h[r]),1024.,float(h[b])-float(h[t])));
}

vertex Raster scene(''')
s=s[:s.index('        // One jittered candidate')]+trees+'''    } else if (o.mode == 1) {
        float4 tile = patches[instance];
        uint base = uint(tile.z);
        o.color = 0;
        if (tile.w==0.) {
            float2 xz = tile.xy+float2(id%33,id/33)*32.;
            p = float3(xz.x,float(heights[base+id])*(1./16.),xz.y);
            if (u.graphics.x==0.) o.normal = baseNormal(heights,int(base),id);
        } else {
            // Morph the high-resolution surface onto the same two triangles
            // as its parent. Shared perimeter vertices never leave the parent.
            uint2 ij = uint2(id%129,id/129), cell = min(ij/4u,uint2(31));
            float2 xz = tile.xy+float2(ij)*8.;
            float2 f = float2(ij-cell*4u)*.25;
            uint corner = cell.y*33+cell.x, k = base+corner;
            float4 h = float4(heights[k],heights[k+1],heights[k+33],heights[k+34])*(1./16.);
            float parent = f.x+f.y<1. ? h.x+dot(f,h.yz-h.x) : h.w+dot(1.-f,h.zy-h.w);
            p = float3(xz.x,parent,xz.y);
            uint j = uint(tile.w)+id;
            float edge = float(min(min(ij.x,ij.y),128u-max(ij.x,ij.y)));
            float weight = (1.-smoothstep(.57,1.,distance(p,u.eye.xyz)/u.range.y))
                         * smoothstep(0.,3.,edge)*smoothstep(745.,836.,parent);
            p.y = mix(parent,float(heights[j])*(1./16.),weight);
            if (u.graphics.x==0.) {
                float3 a = mix(baseNormal(heights,int(base),corner),baseNormal(heights,int(base),corner+1),f.x);
                float3 b = mix(baseNormal(heights,int(base),corner+33),baseNormal(heights,int(base),corner+34),f.x);
                o.normal = mix(a,b,f.y);
                if (edge>0.) {
                    float3 ridge = float3(float(heights[j-1])-float(heights[j+1]),256.,
                                          float(heights[j-129])-float(heights[j+129]));
                    o.normal = normalize(mix(o.normal,normalize(ridge),weight));
                }
            }
        }
'''+s[s.index('    } else {\n        p = mesh[id].pos.xyz;'):]
s=s.replace('fragment half4 paint(',city+'\n'+canopy+'\nfragment half4 paint(')
s=s.replace('rgb = in.color*tint*(.57+.51*direct*lit+.15*overcast);','rgb = forestColor(p,n,in.color,in.material,lit,dist,u);')
s=s.replace('if (in.mode==4) {','if (in.mode==4 || in.mode==7) {').replace('} else if (abs(p.y-5.)<.24) {','} else if (in.mode==4 && abs(p.y-5.)<.24) {')
s=s.replace('rgb = surfaceBRDF(in.color*.54,0.,.245,.78,n,-dir,sun,radiance,','''float3 pigment = in.mode==7 ? in.color : in.color*.54;
                    rgb = surfaceBRDF(pigment,0.,.245,.78,n,-dir,sun,radiance,''').replace('                    rgb += (1.-day)*float3(.46,.32,.155)','                    if (in.mode==4) rgb += (1.-day)*float3(.46,.32,.155)')
s=s.replace('''        float fog = 1.-exp(-(.000225+.00031*rain+.00115*mist)*dist);
        fog = mix(fog,1.,smoothstep(5700.,8060.,dist));''','''        if (in.mode==7) rgb = cityFinish(rgb,p,n,in.color,in.material,dist,u);
        // Merge into the horizon before the CPU stops issuing terrain draws.
        float valley = (1.-smoothstep(180.,1250.,p.y)) * smoothstep(330.,2100.,dist);
        float density = .000195+.00031*rain+.00105*mist+valley*(.000047+.00028*mist);
        float fog = 1.-exp(-density*dist);
        fog = mix(fog,1.,smoothstep(.69,.985,dist/u.range.x));''')
p.write_text(s)
p=Path('App/Lighting.swift')
s=p.read_text().replace('    var graphics = V4(0, 0, 0, 7)','    var graphics = V4(0, 0, 0, 7)\n    var range = V4(8192,990,0,0) // atmosphere and fine mesh cutoffs in metres')
p.write_text(s)
p=Path('App/Engine.swift')
s=p.read_text().replace('    private let terrain: Terrain','    private let terrain: Terrain\n    private let city: BayCity')
s=s.replace('        terrain = Terrain(device)','        terrain = Terrain(device)\n        city = BayCity(device)')
s=s.replace('            u.optics.z = 1\n','''            u.optics.z = 7
            encoder.setVertexBytes(&u,length:MemoryLayout<Uniforms>.stride,index:1)
            city.draw(encoder,camera:camera,light:region,visibility:camera.visibility)
            u.optics.z = 1
''')
s=s.replace('terrain.drawTrees(encoder)','terrain.drawTrees(encoder,camera:camera,light:region)').replace('terrain.drawTrees(enc)','terrain.drawTrees(enc,camera:camera)').replace('''        uniforms(1)
        terrain.draw''','''        uniforms(7)
        city.draw(enc,camera:camera,light:nil,visibility:camera.visibility)
        uniforms(1)
        terrain.draw''')
s=s.replace('        let camera = TerrainCamera(eye:eye,right:right,up:up,forward:forward,aspect:aspect,tangent:tangent)','''        let limit = TerrainCamera.cutoff(rain:u.weather.y,mist:u.weather.z)
        let camera = TerrainCamera(eye:eye,right:right,up:up,forward:forward,aspect:aspect,tangent:tangent,
                                   visibility:limit,economy:lighting.profile.steps <= 16)
        u.range = V4(limit,camera.fineLimit,0,0)''').replace('let limit = game.mode','let gateLimit = game.mode').replace('in state.passed..<limit','in state.passed..<gateLimit')
s=s.replace('''        let spread = (abs(right.z)*aspect+abs(up.z))*u.optics.y
        if !(forward.z > spread && eye.z > -55) && !(forward.z < -spread && eye.z < -2350) {''','''        let field = V3(0,40,-1200), fieldSize = V3(325,46,1160)
        if camera.sees(field,fieldSize) && simd_length_squared(simd_max(abs(camera.eye-field)-fieldSize,.zero)) < limit*limit {''')
s=s.replace('    func frame(_ now: Double) -> Snapshot {','    func frame(_ now: Double, city: BayCity? = nil) -> Snapshot {')
s=s.replace('        let state = flightUpdate(flight,input,elapsed)','''        var state = flightUpdate(flight,input,elapsed)
        if let city, state.stage == Airborne && state.pose.y < 245 {
            let p = state.pose, end = V3(p.x,p.y,p.z)
            if city.intersects(end) { state = flightCityContact(flight) }
        }''').replace('game.frame(CACurrentMediaTime())','game.frame(CACurrentMediaTime(),city:city)')
p.write_text(s)
p=Path('Core/Flight.h')
s=p.read_text().replace('MissedRunway, GearNotDown','MissedRunway, GearNotDown, CityContact').replace('Gate routeGate','Snapshot flightCityContact(Flight *);\nGate routeGate')
p.write_text(s)
p=Path('Core/Flight.cpp')
s=p.read_text().replace('namespace {\n// Coordinate-based','''Snapshot flightCityContact(Flight *s) {
    if (s->stage == Airborne && !s->finished()) s->recover(CityContact);
    return flightUpdate(s,{},0);
}

namespace {
// Coordinate-based''')
p.write_text(s)
p=Path('App/SkyArc.swift')
p.write_text(p.read_text().replace('case GearNotDown:','case CityContact: return "碰到建筑  ·  重新出发"\n            case GearNotDown:'))
