"""Use only the frozen 218 manifest and signed R2 static ledgers, never reopen packed assets."""
from collections import Counter, defaultdict
import io
import re
import struct
import sys
from assemble import D, P, R3, ROOT, LIBS, rows, hashes, table, save, sha
from patch import _function


def cell(v):
    def f32(n):
        return struct.unpack('<f',struct.pack('<f',n))[0]
    return min(767,max(0,int(f32(f32(v)+24576.)/64.)))


def audit(emit):
    baseline = hashes(D/'baseline/218.sha256')
    freeze = hashes(P.parents[1]/'input.sha256')
    linked = []
    def take(name, use):
        path = P/'evidence'/(name+'.csv')
        pin = freeze['F1/evidence/'+path.name]
        assert sha(path.read_bytes()) == pin
        data = rows(path)
        linked.append((str(path.relative_to(D)),pin,len(data),use,'218 only','F1'))
        return data
    sources = take('light_sources','逐流来源与编码')
    lights = take('lights','逐灯位置、相位、登记格')
    payloads, grid, counts = defaultdict(bytearray), Counter(), Counter()
    for r in lights:
        k = r['stream']
        a = payloads[k,r['source']]
        assert int(r['global_0']) == counts[k] and int(r['local_0'])*16 == len(a)
        raw = bytes.fromhex(r['raw_le'])
        x,y,z,w = struct.unpack('<4f',raw)
        assert (x,y,z,w)==tuple(float(r[c]) for c in ('x','y','z','ground_or_phase'))
        bins = list(map(int,r['grid_cells_0'].split()))
        assert bins == ([] if k=='lights' else [bz*768+bx for bz in range(cell(z-35),cell(z+35)+1)
                                                    for bx in range(cell(x-35),cell(x+35)+1)])
        grid.update(bins)
        a.extend(raw)
        counts[k]+=1
    for r in sources:
        assert baseline[r['source']]==r['sha256']
        p = bytes(payloads.pop((r['stream'],r['source'])))
        assert sha(p)==r['payload_sha256'] and len(p)==16*int(r['count'])
    assert not payloads and counts=={'lamps':1784,'lights':103} and len(sources)==18
    assert (len(grid),sum(grid.values()),max(grid.values()))==(2076,7935,25)
    print('Lights',dict(counts),'streams',len(sources),'receivers',len(grid),'registrations',sum(grid.values()))
    marks = take('emissive','逐面或顶点发光材质，非独立灯数')
    assert len(marks)==len({(r['source'],r['index_type'],r['ordinal_0']) for r in marks})==33756
    fixtures = take('fixtures','机场、湖畔、缆车灯具')
    assert len(fixtures)==len({(r['family'],r['local_key']) for r in fixtures})==1110
    parked = take('parked_instances','逐机姿态与模板联接')
    vertices = take('parked_lights','停放机型发光顶点')
    models = Counter(r['model'] for r in vertices)
    assert len(parked)==22 and len(vertices)==480 and sum(models[r['model']] for r in parked)==3360
    provenance = (P/'evidence/fixtures.log').read_text()
    pins = re.findall(r'^([0-9a-f]{64}) (.+)$',provenance,re.M)
    assert len(pins)==9 and all(baseline[path]==h for h,path in pins)
    print('Fixtures',len(fixtures),'emissive',len(marks),'parked',len(parked),'model source pins',len(pins))
    faces = take('face_inventory','逐源材质面、屋顶、门洞及穹顶见证')
    tiles = take('tiles','使用块边界和三角范围，禁用旧资格字段')
    mix = take('fused_seams','老城混合面与屏幕外边缘')
    near = take('near_pairs','邻近候选，不能据此认定共边')
    take('fused_inventory','混合入口小数标签')
    triangles = Counter()
    for r in tiles:
        tri,rem = divmod(int(r['end'])-int(r['first']),3)
        assert not rem and tri>0
        triangles[r['district']]+=tri
    for r in faces:
        assert r['sha256']==baseline[r['source']]
        triangles[r['source'].split('/')[-1].split('.')[0]]-=int(r['triangles'])
    assert not any(triangles.values()) and len(triangles)==8
    assert len(tiles)==455 and len(faces)==117 and sum(int(r['triangles']) for r in faces)==8366240
    assert len({r['vertex_0'] for r in mix})==5892 and len({r['triangle_0'] for r in mix})==5562
    assert len(near)==42
    print('Frozen 218 material groups',len(faces),'tiles',len(tiles),'nearby pairs',len(near))
    save('evidence/inventory.csv',table('source sha256 rows scope reuse owner',linked),emit)


def bridge(emit):
    # Preserve all three historical layers explicitly, without importing any old generator.
    pins = hashes(R3/'manifest.sha256')
    result = []
    for lib in LIBS:
        name = lib+'.metal'
        for mode in ('off','split','on'):
            r2 = (P/mode/name).read_text()
            control = (R3/'control'/mode/name).read_text()
            literal = (R3/'literal'/mode/name).read_text()
            third = (R3/mode/name).read_text()
            for folder,src in (('control/',control),('literal/',literal),('',third)):
                assert sha(src)==pins[folder+mode+'/'+name]
            assert r2==control and (r2==literal)==(mode!='on')
            if mode=='off':
                assert third==r2
            else:
                pred = _function(third,'bool f1_at_night')
                reverse = third.replace(pred+'\n\n','').replace('f1_at_night(g)','at_night()' if lib=='night' else 'at_night(g)')
                assert reverse == literal
                fs = (P/'split'/name).read_text()
                assert _function(third,'inline F1Surface f1_forward')==_function(fs,'inline F1Surface f1_forward')
                assert ('if (s_22.part == 7.0)' in _function(third,'inline metal::float4 f1_landscape'))==(mode=='split')
            result.append((lib,mode,sha(r2),sha(control),sha(literal),sha(third),r2==control,r2==literal,
                           r2==third,mode!='off',mode=='on'))
    save('evidence/lineage.csv',table('library mode actual_r2 r3_control r3_literal r3_final control_matches literal_matches final_matches r3_period_wrapper r3_geometry_projection',result),emit)
    print('R2 vs R3 control/literal/final direct matches',*(sum(r[i] for r in result) for i in (6,7,8)))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    audit('--emit' in sys.argv)
    bridge('--emit' in sys.argv)

