"""Static audit of delivered sources against the sealed parent and clean A1."""
import sys
import re
from pathlib import Path
from hashlib import sha256
import patch
from verify import HERE,check


def audit(batch):
    root=batch/'reviews/R6/F5'
    check(sha256((root/'input.sha256').read_bytes()).hexdigest()=='158aee35619f74083099320c2468f4f41ae3f72445b01c484d883fbd668ee4a1','parent fingerprint')
    for item in (root/'input.sha256').read_text().splitlines():
        expected,file=item.split('  ',1)
        check(sha256((root/'input'/file).read_bytes()).hexdigest()==expected,file)
    print('Frozen R6 parent verified',len((root/'input.sha256').read_text().splitlines()))
    parent=root/'input/F5'
    a=patch.frozen(batch/'baseline/A1')
    for lib in patch.LIBS:
        src=a[lib];mask=patch._mask(src)
        protected=['scene_ray','reflectedHit','reliefHit','water_radiance','city_reflection','terrainReturn',
                   'building_light','flying','air_intersection','airHit','noise','gradient','packet','bed']
        base={k:patch._function(src,k,mask) for k in protected}
        for arm in patch.ARMS:
            for mode in ('split','on'):
                path=Path('evidence')/(arm+'-'+mode)/(lib+'.metal')
                old=(parent/path).read_text()
                new=(HERE/path).read_text()
                expected=patch._replace(old,'// duo219 F5 R6 ','// duo219 F5 R7 ')
                check(expected==new,'nontrivial delta '+str(path))
                m=patch._mask(new)
                for k,v in base.items():check(patch._function(new,k,m)==v,'changed '+k)
                marker='struct sea_vsInput {'
                check(new[new.index(marker):]==src[src.index(marker):],'sea suffix')
                check(new.count(' = scene_ray(')==3 and new.count(' = water_radiance(')==2,'caller count')
                check(not re.search(r'\b(?:f5_(?:stream_\w+|same_request|lake_light|air_\w+)|F5Air|inland_only)\b',m),'retired')
        print(lib,'6 files: only revision marker. 14 frozen helpers, sea suffix and 3/2 call sites. Glass',patch._hash(base['city_reflection']))
    print('PASS inheritance')


if __name__=='__main__':
    audit(Path(sys.argv[1]))
