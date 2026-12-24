"""Offline first-map causal evidence experiment. Device schema 3 only. No launch or acceptance."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys
import map_replay as R

require=R.require


def positive(value):
    return type(value) is int and 0<value<2**64


def seconds(value):
    return type(value) in (Decimal,int) and Decimal(value).is_finite() and 0<value<2**64


def parse(line):
    def unique(items):
        row=dict(items)
        require(len(items)==len(row),'duplicate JSON key')
        return row
    def invalid(_):
        raise ValueError('nonfinite field')
    row=json.loads(line.decode('utf8'),object_pairs_hook=unique,parse_float=Decimal,parse_constant=invalid)
    require(type(row) is dict,'expected evidence object')
    return row


def match(events,meta,seal,marker):
    """Validate the device's actual edges. Timing is never a join key."""
    import re
    run=meta['run']
    entry=meta['entry']
    head,end=events[0],events[-1]
    launch=head['launch']
    require(type(marker['schema']) is int and marker['schema']==3 and marker['launch']==launch and type(launch) is str
            and re.fullmatch('[0-9a-f]{32}',launch) and int(launch,16)>0
            and all(e['launch']==launch and e['run']==run for e in events),
            'missing or crossed launch identity')
    require(entry in ('cold','flight') and head['event']=='renderer' and head['build']==meta['build'] and head['entry']==entry
            and end['event']=='end' and end['cause_bad'] is False and positive(end['build_count'])
            and end['build_count']==1,'missing or overlapping build')
    frames=[r for r in events if r['event']=='frame']
    first=frames[0]
    require(first['map'] is (entry=='cold') and first['serial']==1,'wrong first scene submission')
    def one(kind):
        rows=[r for r in events if r['event']==kind and
              (kind=='ready' or r.get('map') is True and r['serial']==1)]
        require(len(rows)==1,'missing or duplicate '+kind)
        return rows[0]
    ready,f,d,p=map(one,('ready','frame','complete','present'))
    anchors={'build':ready,'installed':ready,'first':first,'encoded':f,
             'committed':f,'complete':d,'present':p}
    for e in events:
        expect={'cause_'+k for k,v in anchors.items() if e is v}
        if e is end:
            expect.add('cause_bad')
        require({k for k in e if k.startswith('cause_')}==expect,'foreign or misplaced cause record')
    nodes={k:e['cause_'+k] for k,e in anchors.items()}
    numeric=('library','serial','epoch','drawable_id','settle_epoch')
    for i,(kind,parent) in enumerate((('build',None),('installed',1),('encoded',2),
                           ('committed',3),('complete',3),('present',3),('first',2)),1):
        edge=nodes[kind]
        extras=({'seal','roster','build','run','entry'} if i==1 else {'clock','installed_s'} if i==2
                else set(numeric)|{'program','map'})
        require(type(edge) is dict and set(edge)=={'id','parent','launch','gen'}|extras
                and positive(edge['id']) and edge['id']==i and edge['launch']==launch
                and positive(edge['gen']) and edge['gen']==end['build_count']
                and edge['parent']==parent and (parent is None or positive(edge['parent'])),
                'bad node identity or parent '+kind)
    root,ins=nodes['build'],nodes['installed']
    require(root['seal']==seal==ready['lab']['seal'] and root['build']==meta['build']
            and positive(root['build']) and root['run']==run and root['entry']==entry,'bad build root')
    roster=root['roster']
    require(set(roster)=={'gen','instances'} and positive(roster['gen']) and roster['gen']==root['gen']
            and type(roster['instances']) is list and roster['instances'],'no bound roster')
    # Frozen 218 Scene::build calls Programs::library once per loaded program,
    # in this order. Night (5) is a stand-alone Pipe, not a Programs instance.
    order=[lib for lib in (0,1,4,2,3) if ready['lab']['libs'][R.LIBS[lib]]['loaded'] is True]
    require(len(roster['instances'])==len(order) and order[:2]==[0,1],'incomplete construction list')
    instances={}
    for expected,item in enumerate(roster['instances'],1):
        lib=item['library']
        seq=item['seq']
        require(set(item)=={'seq','library','sha'} and positive(seq) and seq not in instances
                and seq==expected and R.uint(lib) and lib==order[expected-1],'wrong or duplicate program')
        record=ready['lab']['libs'][R.LIBS[lib]]
        require(record['id']==lib and record['loaded'] is True and record['origin']=='A'
                and item['sha']==record['sha256']==R.BASE[lib],'wrong construction fingerprint')
        instances[seq]=lib
    for kind in ('first','encoded','committed','complete','present'):
        edge=nodes[kind]
        row=first if kind=='first' else f
        require(positive(edge['program']) and instances.get(edge['program'])==row['library']
                and edge['map'] is row['map'] and positive(edge['drawable_id']) and positive(edge['epoch'])
                and all(R.uint(edge[k]) and R.uint(row[k]) and edge[k]==row[k] for k in numeric)
                and (kind=='first' and first is not f or edge['program']==nodes['encoded']['program']),
                'foreign instance, scene, slot or drawable '+kind)
    require(not any(r['event']=='skip' and r.get('reason')=='drawable' and r['seq']<f['seq']
                    for r in events),'unresolved earlier drawable loss')
    require(f['library']==1 and f['rt'] is True and f['preview'] is False
            and f['fx'] is (meta['quality']==1) and f['quality']==meta['quality']
            and f['period']==meta['period'] and tuple(f[k] for k in ('w','h','out_w','out_h'))==
            {1:(1536,1081,2853,2007),2:(2853,2007,2853,2007)}[meta['quality']],'wrong map rendering path')
    require(all(positive(e['epoch']) and positive(e['serial']) for e in (d,p))
            and positive(p['drawable_id']) and positive(p['settle_epoch'])
            and d['epoch']==p['epoch']==f['epoch']==f['seq']+1 and min(d['seq'],p['seq'])>f['seq']
            and d['seq']!=p['seq'] and p['drawable_id']==f['drawable_id']
            and p['settle_epoch']==f['settle_epoch'] and positive(f['settle_epoch'])
            and type(d['status']) is int and d['status']==4 and seconds(p['present_s']),
            'failed GPU, no actual display or unbound callback')
    begin,finish=d['gpu_start_s'],d['gpu_end_s']
    require(ins['clock']=='ca_mach_seconds' and seconds(ins['installed_s']) and seconds(begin)
            and seconds(finish) and ready['s']<=ins['installed_s']<=first['start_s']<=first['submit_s']
            <=f['submit_s']<=begin<finish<=p['present_s'] and begin>ins['installed_s'],
            'unknown or contradictory clock')
    return dict(launch=launch,gen=root['gen'],program=nodes['encoded']['program'],
                first_submission=nodes['first'],frame_seq=f['seq'],epoch=f['epoch'],
                parents={k:[v['id'],v['parent']] for k,v in nodes.items()},
                installed_s=str(ins['installed_s']),gpu_start_s=str(begin),gpu_end_s=str(finish),
                presented_s=str(p['present_s']))


def allocation(events):
    """Device allocation includes other clients of the allocator. No residency inference."""
    rows=[]
    previous=None
    for frame in events:
        if frame['event']!='frame' or frame.get('map') is not True:
            continue
        size=frame.get('allocated_bytes')
        if not positive(size):
            previous=None
            continue
        delta=None if previous is None or frame['serial']!=previous[0]+1 else size-previous[1]
        uploaded=frame.get('charged_bytes')
        rows.append(dict(serial=frame['serial'],allocated_bytes=size,delta_bytes=delta,charged_bytes=uploaded,
                         upload_without_growth=bool(delta is not None and delta<=0 and positive(uploaded))))
        previous=(frame['serial'],size)
    return rows


def analyze(root):
    root=Path(root).absolute()
    report=R.replay(root)
    meta,data,old,digest=R.archive(root)
    require(report['receipt_sha256']==digest,'archive changed')
    result=dict(run=meta['run'],receipt_sha256=digest,original_status=old['status'] if old else None,
                acceptance=False,flight_eligible=False,residency='unproven',first_map='unproven',
                entry=meta['entry'],startup_display='unproven',first_submission=None,
                clock_order='unknown',allocation=[],trace=None)
    if meta.get('protocol')!='map219-r5':
        # Retain allocation observations even if the original presentation failed.
        # Do not promote a damaged console or manufacture installation times.
        if (report['generation_bound'] and report['export']['qualified_source']
                and report['complete_callback_coverage'] and not report['issues']
                and not report['streaming']['issues'] and report['evidence']=='launch.log'):
            result['allocation']=allocation([parse(line[len(R.PREFIX):])
                for line in data['launch.log'].split(b'\n')[:-1] if line.startswith(R.PREFIX)])
        return dict(result,reason='legacy archive has no bound cause protocol')
    if not (report['generation_bound'] and report['export']['qualified_source']
            and report['complete_callback_coverage'] and not report['issues']
            and not report['streaming']['issues'] and old['handoff_confirmed'] is True):
        return dict(result,reason='original source or handoff failed')
    events=[parse(line) for line in data[R.RAW].split(b'\n')[:-1]]
    result['allocation']=allocation(events)
    try:
        marker=R.record(data[R.COMMIT])
        require(marker['schema']==3,'no device cause producer in this archive')
        require(b'DuoCause219' not in data['launch.log'],'unexpected console cause stream')
        trace=match(events,meta,report['resource_seal'],marker)
    except R.ERRORS as exc:
        return dict(result,reason=str(exc))
    return dict(result,first_map='chain_consistent_only',clock_order='consistent_only',trace=trace,
                startup_display='chain_consistent_only' if meta['entry']=='cold' else 'unproven',
                first_submission=trace['first_submission'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--offline',type=Path,required=True)
    try:
        result=analyze(parser.parse_args().offline)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))
        if result['trace'] is None:
            sys.exit(1)
    except R.ERRORS as exc:
        sys.exit('Invalid map source: '+str(exc))
