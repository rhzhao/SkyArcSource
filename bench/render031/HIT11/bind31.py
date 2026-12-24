"""Do not shadow the captured source mesh with a ground altitude."""
from pathlib import Path
import sys,os
x=Path(sys.argv[1]).resolve()
assert x.parent==Path(os.environ['D']).resolve()and x.name.startswith('hit11live')
file=x/'graphics/src/world/revision.rs'
a=file.read_text()
head,seg=a.split('Op::Move { label, target, along } => {',1)
for i,j in [('let src = bind(city, label, target, index, source)?;','let registered = bind(city, label, target, index, source)?;'),('Cut { src, ..Cut::new(label, index, b, Some(by)) }','Cut { src: registered, ..Cut::new(label, index, b, Some(by)) }')]:
 assert seg.count(i)==1,i
 seg=seg.replace(i,j)
assert 'lo - src,' in seg
file.write_text(head+'Op::Move { label, target, along } => {'+seg)
