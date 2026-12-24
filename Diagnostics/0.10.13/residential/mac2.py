from pathlib import Path
import os
d=Path('graphics/src/apple')
src=Path(os.environ['E'])/'src178'/d
(d/'urban.rs').write_text((src/'urban.rs').read_text())
p=d/'scene.rs'
a=p.read_text()
b=(src/'scene.rs').read_text()
i='            if self.leaves.as_ref() != Some(&key) {'
a=a.replace(i,b[b.index('            if b"BGL"'):b.index(i)]+i).replace('b"FGM"','b"FGML"').replace('let restrict=b"BG".contains(&self.urban_arm) && !map;', 'let restrict=false;')
p.write_text(a)
p=d/'review.rs'
p.write_text(p.read_text().replace('FGSMU','FGSMUL').replace("'S','M'","'S','M','L'"))
