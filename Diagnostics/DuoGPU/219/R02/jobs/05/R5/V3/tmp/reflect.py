from pathlib import Path
p=Path('mirror/audit.rs')
s=p.read_text().replace('//! proposal supply their actual submitted runs independently, in call order.', '//! Observe supply actual complete submissions in call order. Neither skips.')
s=s.replace('    pub(super) original: Vec<Run>,\n    pub(super) kept: Vec<Run>,\n','')
s=s.replace('        let mut kept = Vec::new();\n','').replace('''                    if !omit {
                        *kept.last_mut().ok_or("lost kept run")? = last.clone();
                    }
''','').replace('''            if !omit {
                kept.push(r.clone())
            }
''','').replace('original != a || kept != submitted','original != a || a != submitted').replace('mirror submission differs from whole-run proposal','Observe changed original mirror submission')
s=s.replace('            original,\n            kept,\n','').replace('original/kept','A/Observe').replace('skipped','proposals').replace('candidate','observed')
s=s.replace('assert!(make(&p[..1], &r[1..]).is_err());','assert!(make(&p[..1], &r).is_err());').replace('assert!(make(&p[..2], &r).is_err());','assert!(make(&p[..2], &r[1..]).is_err());').replace('p[0].clone()], &r[1..]', 'p[0].clone()], &r')
s=s.replace('make(&p[..2], &r[1..]).unwrap()', 'make(&p[..2], &r).unwrap()').replace('&r,&p[..2],&r[1..]', '&r,&p[..2],&r').replace('&r, &p[..2], &r[1..]', '&r, &p[..2], &r').replace('&r,&p[2..],&r[..1]', '&r,&p[2..],&r')
p.write_text(s)
p=Path('mirror/v1.rs')
s=p.read_text().replace('proposed mirror submissions','Observe submissions').replace('use crate::world::Tile;','''use crate::world::Tile;
use std::collections::BTreeMap;
pub struct Record {
    pub(super) proof: Proof,
    pub(super) uploads: BTreeMap<usize,Upload>,
}''')
s=s.replace('    calls: Vec<Run>,','''    calls: Vec<Run>,
    uploads: BTreeMap<usize,Upload>,
    rejected: bool,''')
s=s.replace('''        if !d.submit''','''        if self.rejected {return Err("mirror ledger already failed");}
        self.rejected=true;
        if !(1..=22).contains(&u.page) || u.vertices==0 || u.indices==0 || u.generation==0
            || self.uploads.insert(u.page,u).is_some_and(|old|old!=u)
            || (u.page==3 && d.proposal) || (!d.proposal && d.covered!=0)
            || !d.submit''').replace('        self.calls.push(draw);','        self.calls.push(draw);\n        self.rejected=false;')
s=s.replace('candidate','observed').replace('-> Check<Proof>', '-> Check<Record>').replace('if self.calls != a', 'if self.rejected || self.calls != a')
s=s.replace('        Proof::new(stamp, self.parents, a, &self.proposed, observed)','''        Ok(Record{
            proof: Proof::new(stamp, self.parents, a, &self.proposed, observed)?,
            uploads:self.uploads,
        })''')
p.write_text(s)
p=Path('mirror/mod.rs')
s=p.read_text().replace('candidate','observed').replace('skipped','proposals')
s=s.replace('use audit::{Check, Proof, Snapshot};','use audit::{Check, Snapshot};\nuse v1::Record;')
s=s.replace("    pub indices: &'a BufferRef,\n",'').replace('proof: Proof,','record: Record,')
i=s.index('    for parent in &proof.parents')
j=s.index('    let shared =',i)
check=s[i:j].replace('&proof.parents','&record.proof.parents').replace('        let u=src.upload;', '''        let u=src.upload;
        let (width,indices)=page.mirror_original();''').replace('if !page.facade','if record.uploads.get(&r.page)!=Some(&u) || width!=u.width || !page.facade').replace('src.indices','indices')
s=s[:i]+s[j:]
s=s.replace('pub(super) fn encode(','''fn sources(record:&Record,pages:&[Source<'_>])->Check<()> {
'''+check+'''    Ok(())
}
pub(super) fn encode(''')
s=s.replace('    let s = &proof.stamp;', '    sources(&record,pages)?;\n    let proof=&record.proof;\n    let s = &proof.stamp;')
s=s.replace('            src.indices,','            src.geometry.mirror_original().1,').replace('        proof,\n        owner:', '        record,\n        owner:')
s=s.replace('now: &Snapshot) -> Check<usize> {','''now: &Snapshot,pages:&[Source<'_>]) -> Check<usize> {
        sources(&self.record,pages)?;''').replace('self.proof','self.record.proof')
p.write_text(s)
p=Path('test_mirror.py')
s=p.read_text().replace("    (root/'geometry.rs').write_text(geom)","    (root/'geometry.rs').write_text(geom+(p/'indices.rs').read_text())")
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace("('/* VB complete */','|| self.vb.as_ref().is_some_and(|state| !state.complete())'),", """('/* VB complete */','|| RUN.get().is_none_or(|r| r.hiz != usize::from(self.vb.is_some())) || self.vb.as_ref().is_some_and(|state| !state.complete())'),""")
p.write_text(s)
