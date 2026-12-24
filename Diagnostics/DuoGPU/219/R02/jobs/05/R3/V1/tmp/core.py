import os
from pathlib import Path
src=(Path(os.environ['OLD'])/'v219.rs').read_text()
head=src[:src.index('    pub(crate) fn visit(')]
head=head.replace('mod c04b219;','mod c04b219;\npub(crate) use c04b219::shore;')
head=head.replace('if r.ix.start != at','if r.class.odd || r.ix.start != at')
head=head.replace('r.ix.is_empty()','r.ix.start%3 != 0 || r.ix.is_empty()')
head=head.replace('#[derive(Debug, Default)]','#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]')
mid=src[src.index('#[derive(Default)]\npub(crate) struct Frame'):src.index('    pub(crate) fn finish(')]
mid=mid.replace('    ) {\n        assert_eq!(page, self.pages, "V1 page order");','''    ) -> Option<()> {
        if page!=self.pages || page>=PAGES || !matches!(width,2|4)
            || (page==0)!=planned.is_none() || (page==0)!=(generation==0) {return None;}''')
mid=mid.replace('let mut expected = Vec::new();','let mut expected = Vec::new();\n        expected.try_reserve_exact(tiles.len()).ok()?;')
mid=mid[:mid.index('        assert_eq!(')]+'        if merged != expected.as_slice() {return None;}\n'+mid[mid.index('        let digest = '):]
mid=mid.replace('self.merged = digest(self.merged, merged);','self.merged = digest(self.merged, merged);\n        Some(())')
Path('v219.rs').write_text(head+Path('tmp/core-middle').read_text()+mid+Path('tmp/core-end').read_text()+src[src.index('// Work in homogeneous'):])
