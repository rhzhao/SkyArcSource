"""Single-edit counterexamples. Mutations never leave memory as executable libraries."""
from dataclasses import dataclass
import re
from oracle import (f32, hex32, adjacent, threshold_neighbors, fn, active_land,
                    scalar_gate, Dispatch, winner, require)


@dataclass(frozen=True)
class Case:
    code: str
    category: str
    scope: str
    old: str
    new: str
    inputs: dict
    probe: object
    path: str='forward'
    level: str='CPU_WITNESS'


def mixture(vertices):
    # Dyadic barycentrics, equal clip W. Exact fragment inputs for this
    # synthetic triangle, no assumption about captured vertex or sample order.
    w=f32(vertices[0]*.5+vertices[1]*.25+vertices[2]*.25)
    return dict(vertices=vertices,barycentric=[.5,.25,.25],w=w,fp32=hex32(w),ny=0.)


def gate_triplet(text,left,right):
    return [scalar_gate(text,left,right,x) for x in threshold_neighbors([float(right)])]


def roof(s,v):
    return Dispatch(s)(v['w'],v['ny'])


def eclipse(s,v):
    require('part == 3.5' in fn(s,'architectural_surface'),'part is not architectural')
    b=active_land(s)
    require('float _e200 = vis_3;' in b and 'building_eclipse(' in b,'visibility input')
    return gate_triplet(b,'_e200','0.04')


def mask(s,v):
    return gate_triplet(fn(s,'district_paving'),'mask_1','0.025')


def solar(s,v):
    # At 0.24, the original 47/53 smoothstep has t=0. Use a second
    # boundary (0.5) to differentiate the day/dusk shadow height banks.
    b=fn(s,'town_sun')
    require('packed_1) - 8.0' in b and 'limits >> 12u' in b,'town layout')
    sun=re.search(r'float _e39 = (0.24f|g.sun.w);',b)
    require(sun is not None,'unsupported specialization')
    value=.24 if sun[1]=='0.24f' else v['sun_w']
    upper=scalar_gate(b,'_e39','0.5',value)
    packed=(v['limits']&4095) if upper else v['limits']>>12
    return dict(sun=hex32(value),height=packed,city_query=v['y']<packed-8.)


def lamps(s,v):
    # Synthetic masonry wall at base height, n=(1,0,0), two co-registered
    # lights along +X. The first is exactly at the exclusion radius.
    b=fn(s,'lamp_irradiance')
    action=re.findall(r'if \(r2_ >= 1156.0\) \{\s*(break|continue);',b)
    require(len(action)==1 and 'pool = _e110 +' in b and 'metal::min(_e140, 0.6)' in b,
            'unsupported lamp loop')
    used=[]
    for i,x in enumerate(v['dx']):
        if x*x>=1156.:
            if action[0]=='break':
                break
            continue
        used.append(i)
    # Control tests visitation, not a CPU reconstruction of lamp radiance.
    return used


def footprint(s,v):
    b=active_land(s)
    operand=re.findall(r'metal::fwidth\((s_22.local|p_72)\)',b)
    require(len(operand)==1 and 'metal::max(0.01, metal::length(_e54))' in b,'unknown footprint')
    p=[f32(x) for x in v['local_x']]
    if operand[0]=='p_72':
        p=[f32(x+v['offset']) for x in p]
    dx=abs(f32(p[1]-p[0]))
    dy=abs(f32(p[2]-p[0]))
    return dict(operand=operand[0],footprint_bits=hex32(max(f32(.01),f32(dx+dy))))


def derivative_scope(s,v):
    b=active_land(s)
    lines=[line.strip() for line in b.splitlines() if 'metal::fwidth(' in line]
    require(len(lines)==1,'lost or duplicated fwidth')
    return dict(before_night=b.index('metal::fwidth(')<b.index('night_scene('),
                unconditional=lines[0]=='metal::float3 _e54 = metal::fwidth(s_22.local);')


def tie(s,v):
    return [winner(s,(v['t'],v['first']),seq)
            for seq in [v['candidates'],list(reversed(v['candidates']))]]


def aircraft(s,v):
    b=fn(s,'scene_ray')
    require('limit_6 = metal::min(reach_5, _e41)' in b,'air bound')
    op=re.findall(r'if \(_e43.d (<|<=) limit_6\)',b)
    require(len(op)==1,'city comparison')
    d=f32(v['air_t'])
    return ['city' if (t<d or (t==d and op[0]=='<=')) else 'air'
            for t in threshold_neighbors([d])]


def relief(s,v):
    b=fn(s,'scene_ray')
    require('rayBias_4 + 0.001f' in fn(s,'reliefHit') and '_e65 > 6.0' in b,'near clamp')
    t=f32(v['t'])
    terrain=f32(v['terrain'])
    require(6.<t<terrain<=f32(6.+f32(.001)),'bad clamped fixture')
    return 'city' if '_e72.x < _e70' in b else 'terrain'


def zero_weight(s,v):
    # City hit is strictly inside reach. Non-contracted float32 reference
    # rounds the smoothstep polynomial to one. The source still records a hit.
    b=fn(s,'scene_ray')
    require('1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)' in b,'unknown weight')
    require('if (_e43.d < limit_6)' in b,'unknown reach test')
    r=f32(v['reach'])
    d=adjacent(r,-1)
    lo=f32(f32(.8)*r)
    x=f32(f32(d-lo)/f32(r-lo))
    weight=f32(1.-f32(f32(x*x)*f32(3.-f32(2.*x))))
    require(d<r and weight==0.,'fixture stopped producing zero weight')
    dropped='if (hit_3.weight == 0.0) { hit_3.d = 12600.0; }' in b
    return dict(distance=hex32(d),weight=hex32(weight),
                relief_bound=hex32(12600. if dropped else d))


def same_color(s,v):
    k,t=winner(s,(v['t'],v['first']),v['candidates'])
    material=v['table'][str(k)]
    return dict(id=k,t=t,material_w=material['w'],rgb=material['rgb'])


def dusk_factor(s,v):
    body=fn(s,'f1_forward') if 'inline F1Surface f1_forward(' in s else active_land(s)
    require('float _e2294 = 0.24f;' in body,'not specialized dusk')
    low=re.findall(r'metal::mix\(4.2, 0.79, metal::smoothstep\(([0-9.]+), 0.79, _e2294\)\)',body)
    require(len(low)==1,'47/53 factor')
    bottom=f32(float(low[0]))
    x=f32(f32(f32(.24)-bottom)/f32(f32(.79)-bottom))
    x=min(1.,max(0.,x))
    t=f32(f32(x*x)*f32(3.-f32(2.*x)))
    return dict(t=hex32(t),factor=hex32(f32(4.2)+f32(f32(f32(.79)-f32(4.2))*t)))


def cases(arm,lib=None):
    common=[
        Case('M1','mixed','f1_forward','material_1 == 32.0','s_22.paint.w == 32.0',
             mixture([31.,32.,32.]),roof),
        Case('M2','mixed','f1_forward','s_22.paint.w <= 45.0','material_1 <= 45.0',
             mixture([45.,46.,45.]),roof),
        Case('M3','mixed','f1_forward','s_22.paint.w == 47.0','s_22.paint.w >= 47.0',
             mixture([47.,48.,47.]),roof),
        Case('M4','mixed','f1_forward','metal::abs(_e2559) < 0.58','metal::abs(_e2559) <= 0.58',
             dict(w=1.,ny=f32(-.58)),roof),
        Case('T1','tie','reflectedHit','candidate < index','candidate > index',
             dict(t=6.,first=7,candidates=[(6.,4),(6.,2),(6.001,1)]),tie),
        Case('T2','tie','scene_ray','_e43.d < limit_6','_e43.d <= limit_6',
             dict(air_t=8.,reach=500.,terrain='miss',scope='conditional city return'),aircraft),
        Case('T3','tie','scene_ray','(_e72.y >= 0.0)','((_e72.y >= 0.0) && (_e72.x < _e70))',
             dict(t=6.0001,terrain=6.0008,ray_y=0.,water=False),relief),
        Case('L1','low_light','f1_landscape','_e200 > 0.04','_e200 >= 0.04',
             dict(part=3.5,dot=1,vis='0.04 and adjacent FP32',direct=True),eclipse,'prelude'),
        Case('L2','low_light','district_paving','mask_1 > 0.025','mask_1 >= 0.025',
             dict(w=1.,coated=False,optics=1.,mask='0.025 and adjacent FP32',ny=0.),mask),
        Case('L3','low_light','town_sun','_e39 > 0.5','_e39 < 0.5',
             dict(limits=40+(120<<12),y=60.,sun_w=.24,view='main',rt=True),solar,'prelude'),
        Case('L4','low_light','lamp_irradiance','if (r2_ >= 1156.0) {\n                    continue;',
             'if (r2_ >= 1156.0) {\n                    break;',
             dict(wall=True,dx=[34.,8.],tag=39,pole=5.),lamps,'night'),
        Case('D1','derivative','f1_landscape','metal::fwidth(s_22.local)','metal::fwidth(p_72)',
             dict(local_x=[0.,.0102,0.,.0102],offset=8192.,other_lane_components='constant'),
             footprint,'all'),
        Case('D2','derivative','f1_landscape','metal::fwidth(s_22.local)',
             '(s_22.paint.w > 32.0) ? metal::fwidth(s_22.local) : metal::float3(0.0)',
             dict(paint_quad=[31.,33.,31.,33.]),derivative_scope,'all','STATIC_REJECT'),
        Case('W1','zero_weight','scene_ray','float _e65 = hit_3.d;',
             'if (hit_3.weight == 0.0) { hit_3.d = 12600.0; }\n    float _e65 = hit_3.d;',
             dict(reach=500.,dist_3=2500.,winner='city',ray_y=0.,d='prev_f32(500)'),zero_weight),
        Case('C1','same_rgb','reflectedHit','distance == closest && candidate < index',
             'distance == closest && candidate == index',
             dict(t=6.,first=4,candidates=[(6.,2)],table={
                 '2':dict(w=65536,rgb=[17,29,43]),'4':dict(w=131072,rgb=[17,29,43])}),same_color),
    ]
    if arm=='F':
        common.extend([
            Case('M5','mixed','f1_forward','material_1 >= 32.0','s_22.paint.w >= 32.0',
                 mixture([31.,32.,32.]),roof),
            Case('M6','mixed','f1_forward','s_22.paint.w >= 47.0','s_22.paint.w > 47.0',
                 mixture([46.,48.,48.]),roof)])
    if lib=='clear_dusk':
        common.append(Case('L5','low_light','f1_forward','metal::smoothstep(0.24, 0.79, _e2294)',
                           'metal::smoothstep(0.20, 0.79, _e2294)',
                           dict(w=47.,sun_w=f32(.24),source='06#1672984 first corner'),dusk_factor))
    return common
