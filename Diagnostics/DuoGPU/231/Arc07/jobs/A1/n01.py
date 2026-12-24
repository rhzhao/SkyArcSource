"""Read-only frozen F, verify dual expressions, source call paths, and numerical
counterexamples. CPU f32 nearest-even probes are NOT a Metal precision bound.
No shader source, PSO or game asset is generated or changed.
"""
import numpy as np, struct
from p1 import *
from material_semantics_checker import classify_f1_forward
def lines_of(note,needle):
    return [i for i,l in enumerate(note,1) if needle in l]
def source():
    check_pins()
    anchors={371:'bool at_night(',374:'return false;',1431:'tracer.intersect(r, nativeVehicle)',
      1616:'air_intersection(',1678:'opaque.intersect(r, nativeScene)',1686:'query.reset(r, nativeScene',
      1725:'if (shadow)',1736:'reflectedHit(',1757:'city_query(',1821:'tracer.intersect(r, nativeRelief)',
      1894:'Bounce scene_ray(',1922:'flying(',1929:'city_ray(',1938:'reliefHit(',
      1954:'water_radiance(',1974:'dist_4 >= 3900.0',1977:'scene_ray(',
      2834:'district_paving(',2857:'metal::rint(a_8.w)',2909:'if (k_6 == 31.0)',
      2922:'water_radiance(p_42',2935:'metal::abs(n_12.y) < 0.58',
      2997:'facade_glass(',3274:'facade_glass(',3944:'MeshIn unpack_survey(',3950:'vertex_.info',
      4454:'metal::rint(s_20.paint.w)',4504:'k_8 == 31.0',4871:'payload = v_16.c',4900:'payload, local_6, v_16.part',
      4908:'inline F1Surface f1_forward(',4968:'material_1 = metal::rint(s_22.paint.w)',
      5018:'wall_finish((material_1 == 64.0) ? 39.0',5031:'kovik_surface(',5040:'facade_glass(',
      5048:'district_paving(s_22.paint',5055:'_e2559 = n_27.y',
      5056:'if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0))',
      5060:'return F1Surface { _e2572, true }',5062:'return F1Surface { metal::float4(c_23, 0.0), false }',
      5065:'inline metal::float4 f1_landscape(',5111:'at_night(g)',5114:'night_scene(',
      5248:'water_radiance(',5584:'s_22.part == 3.5',5585:'f1_forward(s_22,',5586:'if (valueF1.complete)',
      5899:'water_radiance(',6352:'district_paving(s_22.paint',6360:'s_22.paint.w == 31.0',
      10142:'metal::int4 normal_material [[attribute(1)]]',10150:'paint [[user(loc2), center_perspective]]',
      10152:'part [[user(loc4), flat]]',10155:'facade_vs(',10164:'static_cast<float>(a_2.normal_material.w)',
      10165:'unpack_survey(packed_2)',10166:'place(_e12',10168:'_tmp.paint',10662:'paint [[user(loc2), center_perspective]]',
      10670:'facade_fs(',10692:'varyings_50.paint',10695:'f_2.part = 3.5',10697:'f1_landscape(_e4,'
    }
    table=[]
    for name,sign in SHADERS.items():
        file=G/f'bench219/F/{name}.metal'
        assert sha(file.read_bytes())==sign
        lines=file.read_text().splitlines()
        for n,needle in anchors.items():
            assert needle in lines[n-1],(name,n,lines[n-1],needle)
            table.append(dict(library=name,sha256=sign,line=n,required=needle,source=lines[n-1].strip(),
                   role='coupled_N01' if n in (2909,5056) else 'preserve'))
        for needle,places in {
                'f1_landscape(':[5065,10697],'f1_forward(':[4908,5585],
                'district_paving(':[2834,5048,6352],'water_radiance(':[1954,2922,5248,5899],
                'paint.w == 31.0':[5056,6360],'k_6 == 31.0':[2909],
                'k_8 == 31.0':[4504]}.items():
            assert lines_of(lines,needle)==places,(name,needle,lines_of(lines,needle))
    emit('n01_sources.csv',table)
    return len(table)
def f32(v): return np.float32(v)
def bits(v): return struct.pack('>f',float(v)).hex()
def probes(value):
    center=f32(value)
    return [np.nextafter(center,f32(-np.inf)),center,np.nextafter(center,f32(np.inf))]
def branch(w,ny):
    # Local predicates. The last OR only decides complete where f1_forward
    # actually reaches district_paving. Other early exits are deliberately
    # retained; 31.5 rounds to 32 and returns through facade_glass instead.
    w=f32(w);ny=f32(ny);k=np.rint(w)
    a=k==f32(31); b=w==f32(31)
    keep=f32(1)<=k<=f32(5) and abs(ny)<f32(.58)
    return int(a),int(b),int(keep),int(keep or b)
def evaluate():
    out=[]
    nys=[f32(0),*probes(.58),*probes(-.58)]
    values=sorted(set(v for x in [0.5,1,1.3125,2,3,4,5,5.5,29,30,30.5,31,31.5,32,33,37,59,63,64] for v in probes(x)))
    for w in values:
        for ny in nys:
            rounded,raw,retain,terminal=branch(w,ny)
            ref=classify_f1_forward(float(w),float(ny))
            assert rounded==('CAP_WATER_31_RINT_2909' in ref['caps'])
            assert raw==('CAP_WATER_31_EXACT_5056' in ref['caps'])
            assert rounded==(30.5<float(w)<31.5)
            assert not raw or rounded
            if np.rint(w)<32: assert terminal==ref['complete']
            assert (terminal==retain) if not raw else terminal and not retain
            out.append(dict(w=float(w),hex_w=bits(w),ny=float(ny),hex_ny=bits(ny),rint=int(np.rint(w)),
                 water_2909=rounded,raw_5056=raw,preserved_window_term=retain,local_complete_OR=terminal,
                 model_f1_complete=int(ref['complete']),branch=ref['branch'],caps='|'.join(sorted(ref['caps']))))
    assert [branch(x,0)[:2] for x in probes(31)]==[(1,0),(1,1),(1,0)]
    assert branch(30.5,0)[:2]==branch(31.5,0)[:2]==(0,0)
    assert branch(5,.58)==(0,0,0,0) and branch(5,probes(.58)[0])==(0,0,1,1)
    assert np.dot([30.,32.,32.],[.5,.25,.25])==31 and branch(31,1)==(1,1,0,1)
    emit('n01_boundaries.csv',out)
    # Strict sufficient error envelopes with identical authored vertex tags.
    req=[]
    for p,ts in tiles.items():
        ids=material_set(ts); gap=min(abs(k-31) for k in ids)
        assert int(pages[p]['material_min_gap_to31'])==gap
        req.append(dict(page=p,triangle_same_key=1,min_authoring_gap=gap,
             nearest_ids='|'.join(str(i) for i in sorted(ids) if abs(i-31)==gap),
             strict_abs_error_lt_rint=gap-.5 if gap else '',strict_abs_error_lt_raw=gap if gap else '',
             identical_integer_math_no_31=int(gap!=0),hardware_interpolation_bound='',positive_hardware_control='',
             cpu_branch_covered_by_A3=int(ids<=KNOWN_MATERIAL_IDS),P2='F'))
    emit('n01_required_error.csv',req)
    print('CPU f32 predicate rows',len(out),'requirements',len(req),Counter(x['min_authoring_gap'] for x in req))
if __name__=='__main__':
    print('source anchors',source());evaluate()
