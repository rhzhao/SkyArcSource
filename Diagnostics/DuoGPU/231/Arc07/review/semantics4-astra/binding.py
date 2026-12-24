"""L0 lineage, page 19, and direct negative controls at the v3 missed fields. Every mutation is fresh."""
from util import *
import csv, collections, importlib.util
O=D.parents[1]/'228/F406'; D1=O/'jobs/D1'
def records(p):
    with p.open() as f:return list(csv.DictReader(f))
expected=json.loads((D/'review/semantics3-astra/binding-results.json').read_text())
pages={int(r['page']):r for r in records(J/'A1/pages.csv')}
assert [p for p,r in pages.items() if int(r['n31'])>0]==[19] and int(pages[19]['n31'])==96
parents=records(D1/'parent.csv'); assert len(parents)==25769
result={'L0':{},'mutations':{},'frozen_disks':{}}
labels=('A1','B2/ability')
for label in labels:
    src=J/label/'routes.csv'
    r=records(src); l0=[x for x in r if x['level']=='L0']
    assert len(l0)==len(parents)
    serial=collections.Counter(); hints=collections.Counter()
    for record,parent in zip(l0,parents):
        assert all(record[k]==parent[k] for k in ('serial','page','first_index','end_index'))
        s,n,lo,hi,par,count=[int(record[k]) for k in ('serial','page','first_index','end_index','parent','triangles')]
        assert serial[s]==par
        serial[s]+=1
        assert lo%3==hi%3==0 and 0<=lo<hi<=int(pages[n]['triangles'])*3 and hi-lo==3*count
        assert record['route']=='F'
        assert record['hint'] in ({'F',pages[n]['hint']} if label=='A1' else {'F' if int(pages[n]['n31']) else 'N01'})
        hints[record['hint']]+=1
    data=dict(levels=dict(collections.Counter(x['level'] for x in r)),sha256=sha(src),total=len(r),L0=len(l0),non_F=0,bad_parent_or_interval=0,hint=dict(hints))
    assert data==expected['baselines'][label],data
    result['L0'][label]=data
def new_source(case):
    root=fresh('lineage-'+case)
    local=clone(root,'A3')
    module=importlib.util.spec_from_file_location('private_a3',local/'material_semantics_checker.py')
    v=importlib.util.module_from_spec(module);sys.modules[module.name]=v; module.loader.exec_module(v)
    jobs=root/'jobs';v.JOBS_DIR=jobs
    for suffix in ('A1/pages.csv','A1/p1_table.csv','A1/n01_required_error.csv','A1/summary31.csv','A1/routes.csv','B2/ability/pages.csv','B2/ability/visible31.json','B2/ability/routes.csv'):
        from_path=J/suffix;to=jobs/suffix
        to.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(from_path,to)
        assert sha(to)==pins[from_path]
    out=root/'results';out.mkdir()
    return v,jobs,out
def mutate(path,s,t):
    assert path.is_relative_to(R/'tmp')
    data=path.read_bytes()
    assert data.count(s)==1,(path,s)
    path.write_bytes(data.replace(s,t))
row=b'L0,1,46,19,1453986,1492560,F,F,12858\n'
for label in labels:
    for key,alter,reason in [
       ('parent',row.replace(b',46,',b',45,'),'BAD_PARENT_ORDINAL_ROWS: 1'),
       ('triangles',row.replace(b'12858',b'12857'),'BAD_TRIANGLES_OR_RANGE_ROWS: 1'),
       ('hint',row.replace(b'F,F,',b'N01,F,'),'BAD_HINT_ROWS: 1')]:
        tag=label+'_'+key
        v,jobs,out=new_source(tag.replace('/','-'))
        mutate(jobs/label/'routes.csv',row,alter)
        try:v.analyze_d1_and_lock_a1_b2(out)
        except AssertionError as e:
            assert reason in str(e) and not list(out.iterdir()),(tag,str(e))
            result['mutations'][tag]=dict(reason=str(e),v3_rejected=expected['reissued_checks'].get(tag,{}).get('rejected'),rejected=True)
        else:raise AssertionError(tag)
for key in ('d1_materials','d1_parent','a1_pages','b2_pages'):
    v,jobs,out=new_source(key)
    p,h=v.FROZEN_ARCHIVE_SHAS[key]
    local=jobs.parent/('private-'+key+'.csv')
    shutil.copyfile(p,local);assert sha(local)==h==pins[p]
    if key=='d1_materials':mutate(local,b'19,7,31,96\n',b'19,7,30,96\n')
    elif key=='d1_parent':
        first=next(line for line in local.read_bytes().splitlines(keepends=True) if line.startswith(b'1,') and b',19,1453986,1492560' in line)
        mutate(local,first,first.replace(b'1453986',b'1453989'))
    else:
        line=next(x for x in local.read_bytes().splitlines(keepends=True) if x.startswith(b'19,'))
        mutate(local,line,line.replace(b',96,',b',0,',1))
    assert sha(local)!=h
    v.FROZEN_ARCHIVE_SHAS[key]=(local,h)
    try:v.load_canonical_pages()
    except AssertionError as err:
        assert 'Frozen archive SHA mismatch for '+key in str(err)
        result['frozen_disks'][key]=str(err)
    else:raise AssertionError(key)
print(json.dumps(result,indent=2))
