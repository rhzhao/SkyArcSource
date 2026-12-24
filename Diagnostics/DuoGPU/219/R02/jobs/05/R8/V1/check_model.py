"""Cross-check the compressed-asset model against C04's independent page inventory."""
import csv
import re
import sys

from index_model import D,HERE, narrow, model


def rows(name):
    with (HERE/'evidence'/name).open(newline='') as f:
        return [{k:(v if k=='window' else int(v)) for k,v in row.items()} for row in csv.DictReader(f)]


def check():
    pages,parents,windows=map(rows,('pages.csv','parents.csv','windows.csv'))
    direct,sums=model((HERE/'evidence/parents.csv').read_bytes())
    assert pages==direct and windows==sums
    other=(D/'reviews/R7/05/input'/'C04/evidence/index_stats.log').read_text().splitlines()
    assert len(pages)==len(other)==22
    count=0
    for row,line in zip(pages,other):
        x=dict(re.findall(r'(\w+)=(\w+)',line))
        for a,b in [('vertices','verts'),('indices','indices'),('max_ix','max_index'),('width','width'),
                    ('parents','parents'),('parent_fit_ix','u32_narrowable_indices')]:
            assert row[a]==int(x[b])
        n=sum(row['width']==4 and narrow(p['min_ix'],p['max_ix']) for p in parents if p['page']==row['page'])
        assert n==int(x['u32_narrowable_parents'])
        assert row['restart_risk_refs']==0 and x['u16_restart_exposed']=='false'
        count+=n
    assert count==154 and len(parents)==455
    assert sum(row['refs_65535'] for row in pages if row['width']==4)==34
    print('C04 agreement, 22 page extents, widths, parents, max index, risk and narrowable counts:',count)
    for m in windows:
        print(m['period'],m['window'],'u32 fit %.6f%% nominal logical bytes %.6f%%' %
              (100*m['merged_fit_ix']/m['u32_ix'],100*m['logical_delta_B']/m['original_B']))
        assert m['aligned_fit_ix']<=m['merged_fit_ix']<=m['parent_fit_ix']<=m['u32_ix']
        assert m['logical_delta_B']==2*m['merged_fit_ix']
        assert m['window']!='east' or m['merged_fit_ix']==0


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_model.py')
    check()
