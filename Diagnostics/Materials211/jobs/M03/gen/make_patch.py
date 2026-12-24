import sys
from pathlib import Path
src = Path(sys.argv[1]).read_text().split('\n')
def lines(a, b):  # 1-based inclusive
    return '\n'.join(src[a-1:b]) + '\n'
new = lambda n: Path('new', n).read_text()
hills_old = lines(151, 174)
hills_new = (hills_old.replace('fn hills(s:Surface)->vec4f{', 'fn terra_hills(s:Surface,k:TerraShare)->vec4f{', 1)
                     .replace('var rock=city_floor(ridge_color(p,n),p,footprint);', 'var rock=city_floor(terra_ridge(p,n,k).rgb,p,footprint);', 1)
             + 'fn hills(s:Surface)->vec4f{return terra_hills(s,terra_none());}\n')
assert hills_new.count('terra_ridge(p,n,k)') == 1 and hills_new.count('fn terra_hills') == 1
edits = [
    ('crags', lines(25, 46), new('crags.wgsl')),
    ('snowpack', lines(63, 70), new('snowpack.wgsl')),
    ('resort_sand', lines(73, 81), new('resort_sand.wgsl')),
    ('ridge_color', lines(82, 97), new('ridge_color.wgsl')),
    ('night_rock', lines(114, 126), new('night_rock.wgsl')),
    ('hills', hills_old, hills_new),
    ('terrain', lines(737, 829), new('terrain.wgsl')),
]
assert edits[0][1].startswith('fn crags(') and edits[1][1].startswith('fn snowpack(')
assert edits[2][1].startswith('fn resort_sand(') and edits[3][1].startswith('fn ridge_color(')
assert edits[4][1].startswith('fn night_rock(') and hills_old.startswith('fn hills(')
assert edits[6][1].startswith('   var exposed=1.;') and src[829].startswith(' }else if s.part>=90.{')
tpl = Path('patch_template.py').read_text()
Path(sys.argv[2]).write_text(tpl.replace('EDITS = None', 'EDITS = ' + repr(edits)))
