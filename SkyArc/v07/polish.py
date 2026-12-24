from pathlib import Path
p=Path('App/SkyArc.swift')
s=p.read_text()
a=s.index('    var body: some View {',s.index('struct PowerPanel'))
b=s.index('\n}\n\n#if os(iOS)',a)
s=s[:a]+'''    private var power: some View {
        VStack(alignment:.leading,spacing:4) {
            Text("油门  \\(game.thrustPercent)%").foregroundStyle(lime)
            GeometryReader { bar in
                Capsule().fill(.white.opacity(0.24))
                    .overlay(alignment:.leading) {
                        Capsule().fill(lime).frame(width:bar.size.width*CGFloat(game.thrustPercent)/100)
                    }
            }.frame(height:4)
        }.frame(width:compact ? 68 : 88).padding(.horizontal,6)
    }

    private var gearState: some View {
        VStack(spacing:3) {
            Text("起落架").foregroundStyle(.white.opacity(0.68))
            Text(label).lineLimit(1).minimumScaleFactor(0.76)
        }.frame(width:compact ? 56 : 76)
    }

    private var commands: some View {
        HStack(spacing:compact ? 5 : 7) {
            command("收轮",GearUp)
            command("放轮",GearDown)
            command("自动",GearAuto)
        }
    }

    var body: some View {
        Group {
            if game.cockpit {
                VStack(spacing:6) {
                    HStack(spacing:6) { power; gearState }
                    commands
                }
            } else {
                HStack(spacing:compact ? 5 : 7) { power; gearState; commands }
            }
        }
        .font(.system(size:compact ? 12 : 14,weight:.semibold,design:.rounded))
        .monospacedDigit()
        .padding(5).background(ink.opacity(0.82),in:RoundedRectangle(cornerRadius:15))
        .padding(.top,game.cockpit ? (compact ? 66 : 82) : 0)
        .padding(.trailing,game.cockpit ? (compact ? 12 : 24) : 0)
        .padding(.bottom,game.cockpit ? 0 : (compact ? 10 : 23))
        .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:game.cockpit ? .topTrailing : .bottom)
    }'''+s[b:]
s=s.replace('Text("起落架").foregroundStyle(.white.opacity(0.68))','Text("起落架").foregroundStyle(.white.opacity(0.8))')
p.write_text(s)
# Higher frequency clumps and asymmetry in the near canopy.
p=Path('App/Forest.swift')
s=p.read_text().replace('let layers = [5,2,1][level], sides = [9,6,5][level]','let layers = [6,3,1][level], sides = [12,7,5][level]')
s=s.replace('let lateral = level == 0 && tier < 4','let lateral = level == 0 && tier < 5').replace('radial(tier,4,0.12)*0.175','radial(tier,5,0.12)*0.177')
s=s.replace('let fir = r*width*(1+0.132*lobe)+up*(skirt-0.052*lobe)','''let needles: Float = i%2 == 0 ? 1.10 : 0.81
                let fir = r*width*needles*(1+0.17*lobe)+up*(skirt-0.067*lobe)''').replace('0.94+0.086*lobe','0.96+0.136*lobe').replace('oakY+0.054*lobe','oakY+0.081*lobe')
p.write_text(s)
p=Path('App/Scene.msl')
s=p.read_text()
s=s.replace('''        float2 radial = v.xz*float2(1.12,.88+.39*seed.y);''','''        bool bark = shape.color.w<0.;
        float branch = fract(shape.pos.x*19.8+shape.pos.z*15.36+seed.y*7.72);
        if (!bark) {
            // Individual silhouettes are stable in world space and in the sun pass.
            v.y += (branch-.5)*.095;
            v.xz *= .91+.21*branch;
            v.xz += (seed.zw-.5)*v.y*.143;
        }
        float2 radial = v.xz*float2(1.12,.88+.39*seed.y);''')
s=s.replace('            bool bark = shape.color.w<0.;\n            o.material','            o.material')
s=s.replace('float3(.107,.222,.078),float3(.359,.481,.153)','float3(.086,.209,.105),float3(.307,.406,.157)').replace('float3(.036,.126,.098),float3(.168,.323,.149)','float3(.037,.129,.112),float3(.156,.284,.166)')
s=s.replace('''            o.normal = float3(v.x,bark ? .001 : .039+.24*v.y,v.z);''','''            float2 uneven = bark ? float2(0) : (float2(branch,fract(11.82*branch))-.5)*.185;
            o.normal = float3(v.x+uneven.x,bark ? .001 : .025+.23*v.y,v.z+uneven.y);''')
s=s.replace('''    if (dist<440.) {
        float2 uv = p.xz+p.y*float2(.66,-.81);
        float detail = noise(uv*.87)-.5;
        color *= 1.+.69*detail*(1.-smoothstep(190.,440.,dist));
        if (dist<140.) {
            float2 grain = material>.5 ? uv*4.5 : float2((p.x+p.z)*17.,p.y*.92);
            color *= 1.+.46*(noise(grain)-.5)*(1.-smoothstep(45.,140.,dist));
        }
    }''','''    if (dist<770.) {
        float2 uv = p.xz+p.y*float2(.66,-.81);
        // Layer mossy leaf clusters over a darker branch network. Band-limit
        // detail rather than tracking individual leaves beyond a pixel.
        float detail = noise(uv*.81)-.5;
        float cells = noise(turnField(uv)*.33)-.5;
        float close = 1.-smoothstep(240.,770.,dist);
        color *= 1.+(.84*detail+.43*cells)*close;
        if (dist<380.) {
            float2 grain = material>.5 ? uv*2.4 : float2((p.x+p.z)*17.,p.y*.92);
            float leaf = noise(grain+.61*cells)-.5;
            float broken = leaf + .54*detail;
            float layer = 1.-smoothstep(130.,380.,dist);
            color *= 1.+.83*leaf*layer;
            color += float3(.076,.071,.018)*smoothstep(.10,.53,broken)*layer*material;
            direct = saturate(direct+.53*broken*layer);
            if (dist<117.) {
                float glint = noise(turnField(uv)*6.1+leaf);
                color *= 1.+.48*(glint-.5)*(1.-smoothstep(58.,117.,dist));
            }
        }
    }''')
s=s.replace('''    growth = mix(growth,tropical,island);''','''    growth = mix(growth,tropical,island);
    // Carry a broken canopy tone into the middle distance beyond tree LODs.
    float forestBand = smoothstep(10.,68.,p.y)*(1.-smoothstep(610.,812.,p.y));
    float mass = noise(p.xz*.013+.34*crag);
    float woods = forestBand*smoothstep(.21,.59,mass)*(1.-desert);
    float flecks = noise(p.xz*.12+.74*chips);
    float3 undergrowth = mix(float3(.052,.128,.102),float3(.214,.33,.133),
                            saturate(.5*canopy+.5*flecks));
    growth = mix(growth,undergrowth,woods*(.40+.48*smoothstep(230.,1220.,dist)));''')
s=s.replace('''        return mix(rgb*(masonry ? 1. : .56),pane,glass);''','''        float street = smoothstep(6.3,16.,p.y);
        float strip = 1.-.12*(1.-smoothstep(.04,.11,abs(fract(uv.y)-.14)))*detail;
        if (!masonry) {
            float skyBand = smoothstep(.08,.72,p.y/190.);
            pane *= mix(float3(.69,.76,.88),float3(1.07,1.14,1.18),skyBand);
            pane += u.light.w*float3(.043,.063,.091)*skyBand;
        }
        return mix(rgb*(masonry ? 1. : .56),pane,glass)*strip*(.78+.22*street);''')
s=s.replace('    if (abs(p.y-6.)<.025 && n.y>.97 && dist<1950.) {','''    if (dist<990. && n.y>.45 && p.y>6.25 && material==1.) {
        float fade = 1.-smoothstep(370.,990.,dist);
        float2 uv = p.xz+.87*p.y;
        float joints = min(abs(fract(uv.x*.237)-.5),abs(fract(uv.y*.237)-.5));
        float tile = (1.-smoothstep(.004,.036,joints))*(1.-smoothstep(120.,345.,dist));
        float pebble = noise(uv*1.07);
        float stain = noise(uv*.14);
        rgb *= 1.+fade*(.16*(pebble-.5)+.21*(stain-.5)-.12*tile);
    }
    if (abs(p.y-6.)<.025 && n.y>.97 && dist<1950.) {''')
p.write_text(s)
p=Path('Checks/Render.swift')
s=p.read_text().replace('state.pose.pitch = -0.09','state.pose.pitch = -0.017').replace('x:-7280,y:1150,z:11200,bank:-0.19,pitch:-0.18,heading:-0.64','x:-7490,y:1150,z:11200,bank:-0.25,pitch:-0.062,heading:0.98').replace('state.pose.z)+245','state.pose.z)+340')
p.write_text(s)
