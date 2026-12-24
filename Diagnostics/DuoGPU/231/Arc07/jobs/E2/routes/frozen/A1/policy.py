"""A1 Arc07. Registered exterior style only. No shader, face, packed key,
raster or submission information is accepted as a style input.
Frozen before applying any classifier to the archived geometry.
"""
from pathlib import Path
import ast

ROOT = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
K = ROOT / 'graphics/tools/kovik'
BASE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
B = BASE/'228/F406/work/f230'
D1 = BASE/'228/F406/jobs/D1'
PACK = {i:B/'graphics/assets'/('atlas'+str(v))/f'{i:02d}.z'
        for i,v in enumerate([150,150,152,152,150,152,150,154], start=1)}
OLD = set('阶梯 偏脊 折腰 山花 钟形 晒台 排窗 灯脊 曲颈 双脊 仓阁 织坊'.split())
def read_east():
    module = ast.parse((K/'east150.py').read_text())
    table, = [ast.literal_eval(s.value) for s in module.body if isinstance(s,ast.Assign)
             and any(isinstance(t,ast.Name) and t.id=='_TYPES' for t in s.targets)]
    assert len(table) == 12
    # Architectural design values, before edge reveals, service shafts or doors.
    return {family:(float(row[4]),float(row[5])) for family,row in table.items()}
EAST = read_east()

def classify(family, use, finish, bays, roof):
    """O ordinary incl. shopfronts, M broad glazing, S bespoke, F unknown.
    Never infer absence of water/glass or any capability from these labels.
    """
    if not all((family,use,finish,bays,roof)): return 'F','incomplete'
    if family in OLD and use in ('街宅','店住') and '砖' in finish and '石' in finish:
        return 'O','old_punched_1.17_or_1.49m_shopfront_retained'
    if use=='湖畔公寓' and '砖石' in finish and '铝窗' in finish:
        return 'O','lake_punched_0.56_span_balcony_retained'
    if family in EAST and '金属' in finish and '玻璃' in finish:
        pitch, solid = EAST[family]
        if solid <= .32: return 'M','wide_nominal_opening_ge68pct'
        if solid >= .45: return 'O','narrow_nominal_opening_le55pct'
        return 'F','intermediate_nominal_opening'
    if family.startswith(('南岸店铺-','南岸公寓-','球场木屋-')):
        return 'O','south_shop_house_with_stories'
    if use in ('厂务办公','工坊','LOFT','展厅') and '砖/石楣/钢框/玻璃' in finish:
        return 'O','industrial_bay_with_brick_lintel'
    if (family in ('rotunda-temple','十二边石塔','lookout-tower','双雪丘采光壳','折湾三翼酒店',
                   'arena-oval-flared-bowl','stadium-four-stand-open-corner','Sund lookout',
                   'Helix through truss','opera-folded-marble','收分砖烟道','Terminus')
        or family.startswith(('castle-','wall-','raadhus-','galleria-'))):
        return 'S','bespoke_landmark'
    return 'F','no_specialized_template'

def candidate(labels):
    # No common template assumed for a cross-family or unlabelled batch.
    kinds=set(labels)
    if len(kinds)==1 and kinds <= {'O','M'}: return next(iter(kinds))
    return 'F'

def vet(hint, *, same_stamp, ready, f_available, well_formed, known,
        rounded31_impossible, raw31_impossible, semantic_map_ok, positive_control):
    # Single capability, no change to raster interpolation. Fail closed on
    # missing or stale data. None never means "proved".
    if not f_available: return 'A'
    if hint not in ('O','M','N01'): return 'F'
    if all(x is True for x in (same_stamp,ready,well_formed,known,rounded31_impossible,
                                raw31_impossible,semantic_map_ok,positive_control)):
        return hint
    return 'F'
