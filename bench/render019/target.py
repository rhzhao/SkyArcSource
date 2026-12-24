"""Third Mac experiment on the lab copy only. Uncouple night from the flag mask."""
from pathlib import Path
import os

x=Path(os.environ['X']).resolve()
assert __debug__ and x == Path('/Volumes/SkyArcStorage/Diagnostics/0.10.19/metal')
p=x/'src189'/'graphics/src/apple'
pipeline=(p/'pipeline.rs').read_text()
review=(p/'review.rs').read_text()
for old,new in [
    ('(selector!=5 && fs=="terrain_fs") || (selector!=4 && fs=="ridge_fs")',
     '(!matches!(selector,5|9) && fs=="terrain_fs") || (!matches!(selector,4|6|7|8) && fs=="ridge_fs")'),
    ('special.get_function(fs,Some(v))?', 'special.get_function(fs,(selector<6).then_some(v))?'),
    ('let focused = src.contains("flags_019");',
     'let focused = src.contains("flags_019") || src.starts_with("// split_");'),
    ('let select_019=if src.starts_with("// focus_4")',
     'let select_019=if src.starts_with("// split_") {src.as_bytes()[9]-b\'0\'} else if src.starts_with("// focus_4")'),
]:
    assert pipeline.count(old)==1
    pipeline=pipeline.replace(old,new)
assert review.count('"12345"')==1 and review.count('"DFPUN145"')==2
review=review.replace('"12345"','"123456789"').replace('"DFPUN145"','"DFPUN1456789"')
(p/'pipeline.rs').write_text(pipeline)
(p/'review.rs').write_text(review)
