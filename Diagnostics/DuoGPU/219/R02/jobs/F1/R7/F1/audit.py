"""R7 private read-only analysis of the exact R6 gate evidence. No tool changes."""
import ast
import json
import re
from collections import Counter
from copy import deepcopy
from assemble import ROOT,P,PARENT,LIBS,digest,frozen,rows,table,write

def records(report):
    return Counter((x['level'],x['lib'],x['where'],x['cat'],x['msg'])
                   for x in report['findings'] if x['level'] in ('WARN','FAIL'))

def triples(record):
    level,lib,where,category,message=record
    functions=[]
    if where not in ('*',lib):
        functions=[where]
    elif category in ('链','进包') and '[' in message:
        functions=ast.literal_eval(re.search(r"\['[^]]+\]",message).group(0))
    # Library identity and whole-bundle findings have no function.
    for fn in functions or ['<group>' if lib=='*' else '<library>']:
        yield level,lib,fn,category

def verdict(check,apply,stamps,selector,mode):
    why=[]
    for c in (check,apply):
        if not c['package'] or c['mode']!=mode or any(c[x] for x in ('waive','allow_missing','allow_bind','allow_ray_kernel')):
            why.append('options')
        if c['cand_sha256']!=stamps: why.append('identity')
        if any(x['level'] not in ('FAIL','WARN','INFO') for x in c['findings']):
            why.append('unknown severity')
        if any(x['level']=='FAIL' for x in c['findings']): why.append('failure')
    if check['frozen']!=stamps or apply['patch_sha256']!=selector: why.append('pins')
    if records(check)!=records(apply): why.append('disagreement')
    if not apply['written'] or apply['out_sha256']!=stamps: why.append('writer')
    return sorted(set(why))

def negative(control):
    a,b,stamps,sha,mode=control
    assert not verdict(*control)
    failures=[]
    for name in ('waiver','missing','mode','lib','selector','write','extra','level','message','scope','category','duplicate','unknown'):
        x,y=deepcopy(a),deepcopy(b)
        dummy={'level':'WARN','cat':'链','where':'facade_fs','lib':'hardware','msg':'fixture'}
        if name=='waiver': y['waive']=['test']
        elif name=='missing': x['allow_missing']=['night']
        elif name=='mode': x['mode']='on'
        elif name=='lib': del x['cand_sha256']['night']
        elif name=='selector': y['patch_sha256']='wrong'
        elif name=='write': y['written']=False
        elif name=='extra': y['findings'].append(dummy)
        else:
            x['findings'].append(dict(dummy))
            y['findings'].append(dict(dummy))
            if name=='duplicate': y['findings'].append(dict(dummy))
            else:
                key,value={'level':('level','FAIL'),'message':('msg','different'),
                           'scope':('where','facade_vs'),'category':('cat','采样'),
                           'unknown':('level','NEW')}[name]
                y['findings'][-1][key]=value
        denied=verdict(x,y,stamps,sha,mode)
        assert denied,name
        failures.append((name,' '.join(denied)))
    write(ROOT/'evidence/gate_negatives.csv',table('mutation denied_for',failures))

def gates():
    ref=frozen(P,PARENT)
    def checkfile(rel):
        path=P/rel
        assert digest(path.read_bytes())==ref[rel]
        return path
    def gatefile(stem):
        return json.loads(checkfile('evidence/m1/'+stem+'.json').read_text())
    selected=rows(checkfile('selection.csv'))
    dual=rows(checkfile('evidence/m1/dual.csv'))
    assert len(dual)==20 and len(selected)==150
    stats=[]; counts=[]; differences=[]; detail=[]; control=None
    for group in dual:
        f,m=group['family'],group['mode']
        a,b=gatefile(group['check_group']),gatefile(f+'-'+m+'-apply')
        s=[r for r in selected if r['family']==f and r['mode']==m]
        stamps={r['library']:r['source_sha'] for r in s}
        assert tuple(stamps)==LIBS
        for r in s:
            assert ref[r['path']]==r['source_sha'] and ref[r['selector']]==r['selector_sha']
        assert len({r['selector_sha'] for r in s})==1
        args=(a,b,stamps,s[0]['selector_sha'],m)
        if (f,m)==('page','split'):control=args
        reasons=verdict(*args)
        assert not set(reasons).intersection({'pins','identity','options','unknown severity'})
        left,right=records(a),records(b)
        ax=[sum(n for k,n in p.items() if k[0]=='FAIL') for p in (left,right)]
        wa=[sum(n for k,n in p.items() if k[0]=='WARN') for p in (left,right)]
        assert [int(bool(v)) for v in ax]==[int(group['M1_check_exit']),int(group['local_apply_exit'])]
        assert b['written']==(group['wrote_offline']=='True')==bool(not ax[1])
        assert wa==[int(group['warnings'])]*2
        rawdiff=(left-right)+(right-left)
        assert ('disagreement' in reasons)==bool(rawdiff)
        if f in ('material','zero'):
            assert ax==[3,5] and not left-right and sum(rawdiff.values())==2
        else:
            assert not rawdiff and ax[0]==ax[1]
        for record in sorted(set(left)|set(right)):
            detail.append((f,m,*record,left[record],right[record]))
        l,r=(Counter(k for record in data.elements() for k in triples(record)) for data in (left,right))
        for k in sorted(set(l)|set(r)):
            row=(f,m,*k,l[k],r[k],r[k]-l[k])
            counts.append(row)
            if r[k]!=l[k]: differences.append(row)
        # This is an audit, not a package authorization. Never grant routing.
        stats.append((f,m,group['check_group'],*ax,*wa,sum(rawdiff.values()),' '.join(reasons) or 'no gate mismatch','A'))
    assert len(differences)==8 and all(row[2]=='FAIL' and row[3] in LIBS[3:] and row[4]=='<library>'
                                          and row[5]=='契约' and row[-3:]==(0,1,1) for row in differences)
    assert sum(x[3]>0 for x in stats)==sum(x[4]>0 for x in stats)==17
    assert sum(x[7]>0 for x in stats)==4
    fields='family mode level library function category M1_check local_apply apply_minus_check'
    for suffix,items in [('triples',counts),('difference',differences)]:
        write(ROOT/('evidence/gate_'+suffix+'.csv'),table(fields,items))
    write(ROOT/'evidence/gate_raw.csv',table('family mode level library where category message M1_check local_apply',detail))
    write(ROOT/'evidence/gate_summary.csv',table('family mode M1_check_group check_fail apply_fail check_warn apply_warn raw_diff refuse_or_observation selected',stats))
    negative(control)
    print('PASS R6 gate audit, 20 pairs, 17 refused, 4 disagree on details, 8 writer-only library failures. 13 negative controls.')
    print('PASS raw totals check/apply FAIL WARN diff:',[sum(x[j] for x in stats) for j in range(3,8)])
    print('All 20 have no R7 route. No M1 execution, alteration, waiver or pack.')

def live():
    data=[]; src=ROOT/'isolated/material'
    for lib in LIBS:
        name=lib+'.metal'
        a=ROOT/'off'/name
        for m in ('off','split','on'):
            raw=(src/m/name).read_bytes()
            if lib in LIBS[3:] or m=='off': assert raw==a.read_bytes()
        if lib not in LIBS[:3]:continue
        text=(src/'on'/name).read_text()
        split=(src/'split'/name).read_text()
        assert split==(ROOT/'split'/name).read_text()
        assert len(text.encode())-len(split.encode())==316
        lines=text.splitlines()
        at=[i+1 for i,line in enumerate(lines) if 'f1_terminal' in line]
        assert len(at)==2
        start,end=at
        assert 'bool f1_terminal =' in lines[start-1] and 'if (!f1_terminal || _e90)' in lines[end-1]
        span=lines[start:end-1]
        names=['flight_sun','crown_sun','district_shadow','town_sun','building_eclipse']
        offsets=[]
        for fn in names:
            loc=[start+i+1 for i,x in enumerate(span) if ' = '+fn+'(' in x]
            assert len(loc)==1
            offsets+=loc
        assert offsets==sorted(offsets)
        assert lines[end-3:end-1]==['    c_23 = s_22.paint.xyz;', '    float light_5 = 1.0;']
        assert all(q in '\n'.join(lines[end:]) for q in ['f1_forward(', 's_22.part', 's_22.paint.w',' g,'])
        data.append((lib,start,*offsets,end-2,end,end-start,1,5,0,316,'NA','NA','archive'))
    write(ROOT/'evidence/lifetime.csv',table('lib declare flight crown district town building paint consume span_lines possible_extra_predicate crossed_static_sites hypothetical_after_paint_crossings delta_B physical_registers occupancy disposition',data))
    faces=rows(ROOT/'evidence/inherited/face_inventory.csv')
    targets=[x for x in faces if int(x['k']) in [47,49,51,52,53]]
    totals=lambda c:[sum(int(x[c]) for x in group) for group in [targets,faces]]
    assert totals('faces')==[4740,4271111] and totals('dome_count')==[20,18401]
    print('PASS material spans',[(x[0],x[1],x[8]) for x in data],'one possible live predicate; no code motion, no measured occupancy.')
    print('Static face share all %.6f%% dome %.6f%%. Pixel coverage unknown.'%(100*4740/4271111,100*20/18401))

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    gates()
    live()
