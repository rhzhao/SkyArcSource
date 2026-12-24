#!/usr/bin/env python3
"""Verify manuscript links, tabulated values and the preserved repeat."""
import os,re,csv
from pathlib import Path
from run import ROOT,sha,require,verify
from summarize import rows,select
os.chdir(ROOT)
s=Path('report.md').read_text()
links=re.findall(r'\]\(([^)]+)\)',s)
for p in links:
    if p.startswith('https://'):
        require(p.startswith('https://developer.apple.com/'),'external links')
    else:require(Path(p).exists(),p)
def tab(head):
    start=s.index(head)
    lines=s[start:].splitlines()[2:]
    values=[]
    for line in lines:
        if not line.startswith('|'):break
        values.append([cell.strip().replace(',','').replace('*','') for cell in line.strip('|').split('|')])
    return values
bins=tab('| 组 | 面积档')
b=[r for r in rows('data/bins.csv') if r['serial']=='325' and r['face'] in {'cw','ccw','both'}]
require(len(bins)==len(b)==12,'bin count')
for a,r in zip(bins,b):
    require(a[0]==dict(cw='正面',ccw='背面',both='双面')[r['face']],'winding')
    require(a[1]=={'lt025':'<0.25','025to1':'[0.251)','1to4':'[14)','ge4':'≥4'}[r['bin']],'cut')
    for i,k in enumerate('triangles pct_submitted pct_face area_px2 pct_area_all pct_area_face facade_only_pixels'.split(),2):
        require(abs(float(a[i])-float(r[k]))<=0.0005001,(k,a,r))
summary=tab('| 序号 | 秒 |')
actual=rows('data/summary.csv')
require(len(summary)==len(actual)==9,'serial count')
for a,r in zip(summary,actual):
    for i,k in enumerate('serial t draws submitted outside positive_both lt1_triangles lt1_pct_positive_both lt1_pct_area facade_only_pixels'.split()):
        if a[i]=='—':require(not r[k],k)
        else:require(abs(float(a[i])-float(r[k]))<=0.0005001,(k,a,r))
simd=tab('| 机位 | 非空')
require(len(simd)==4,'simd count')
for a in simd:
    r,=select(rows('data/simd.csv'),'serial',a[0][-3:])
    for i,k in enumerate('occupied_2x2 multi_primitive_same_source_tag multi_source_tag primitive_masks unfilled_pct lt1_pct_unfilled'.split(),1):
        require(abs(float(a[i].replace('%',''))-float(r[k]))<=0.0005001,(k,a,r))
r,=select(actual,'serial','325')
totals=tab('| 互斥分类 |')
for a,k,area,pixels in zip(totals,['outside','degenerate','cw','ccw','submitted'],[None,None,'area_cw','area_ccw','area_both'],[None,None,'cw_pixels','ccw_pixels','facade_only_pixels']):
    require(a[1]==r[k] and abs(float(a[2])-float(r[area] if area else 0))<0.0005001 and int(a[3])==int(r[pixels] if pixels else 0),a)
require(verify()==Path('data/inputs.sha256').read_text(),'pinned inputs')
for path in ['outputs.sha256','tables.sha256']:
    for line in Path('data',path).read_text().splitlines():
        h,p=line.split('  ',1)
        require(sha(Path('data',p))==h==sha(Path('repeat',p)),p)
for p in ['owner_checks.log','region_owners.csv','inputs.sha256']:
    require(sha(Path('data',p))==sha(Path('repeat',p)),p)
require(len(rows('precision2/contrast.csv'))==25 and all(r['matches_rounded']==r['same_d1_bucket']=='1' for r in rows('precision2/contrast.csv')),'peer precision')
for r in rows('pixel/pixels.csv'):
    dd=[x for x in rows('pixel/owner_diff.csv') if x['serial']==r['serial'] and x['arm']==r['arm']]
    require(len(dd)==sum(int(r[k]) for k in ['d1_only','alt_only','diff_owner_among_shared']),'owner deltas')
    require(sum(x['d1_source_tag']!=x['alt_source_tag'] and x['d1_page']!='0' and x['alt_page']!='0' for x in dd)==int(r['diff_tag_among_shared']),'material deltas')
print(f'PASS {len(links)} linked destinations, 12 bin rows, 9 frame rows, 4 mask rows, 5 total rows, 53 frozen inputs, repeat hashes and CPU difference evidence.')
