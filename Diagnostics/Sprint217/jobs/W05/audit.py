#!/usr/bin/env python3
"""W05: no build, no driver invocation. Run python3 -B audit.py."""
from pathlib import Path
from hashlib import sha256
from tempfile import mkdtemp
import runpy, re, os, json
J=Path(__file__).resolve().parent
D=J.parents[1]
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
assert __debug__ and J==Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/W05')
os.environ['TMPDIR']=str(J)
rel=Path('graphics/src/apple/geometry.rs')
a=D/'frozen'/rel
b=D/'proof/M03stable/src'/rel
lab=D/'lab'/rel
patch=K/'STREAM/patch.py'
sha=lambda p:sha256(p.read_bytes()).hexdigest()
files=[a,b,patch,lab,a.with_name('scene.rs'),a.with_name('route.rs')]+[K/x for x in ('run.py','replay.rs','nora.py','nora.rs')]
initial={str(p):sha(p) for p in files}
assert sha(a)==sha(b)=='ce89778742a95cefa622b2c2ffe71d1ee33aa0af4aad0c21222eeaa57e5c03c6'
assert sha(patch)=='293790d4a71dcde908127fdcc243d546f582d14183f12ff67a7f455fbdeff1c9'
p=runpy.run_path(str(patch))
assert Path(*p['TARGET'])==rel
root=Path(mkdtemp(dir=J,prefix='copy-'))
target=root/rel
target.parent.mkdir(parents=True)
target.write_bytes(a.read_bytes())
assert not target.samefile(a)
source=a.read_text()
edits=p['EDITS']
def reject(f,reason):
    try: f()
    except SystemExit as e:
        assert reason in str(e),str(e)
        return str(e)
    raise AssertionError('accepted '+reason)
for i,(old,new) in enumerate(edits):
    assert source.count(old)==1
    for n in (0,2):
        mutant=source.replace(old,n*old)
        reject(lambda:p['transform'](mutant),f'anchor {i} found {n} times')
assert p['apply'](root) is None
out=target.read_text()
assert out==p['transform'](source) and sha(target)==sha(lab)
again=reject(lambda:p['apply'](root),'refusing a second apply')
assert out==target.read_text()
reverse=out
for old,new in reversed(edits):
    assert reverse.count(new)==1
    reverse=reverse.replace(new,old)
assert reverse.encode()==a.read_bytes()
def ordered(s,*tokens):
    start=0
    for token in tokens:
        assert token in s[start:],token
        start=s.index(token,start)+len(token)
# Preserve action order, including the control-flow boundaries of the two loops.
actions=['sync_channel(5)','sync_channel(2)','rx.recv()', 'world::detailed_map(id, bake, ATLAS)',
'let size = cost(&m);','self.costs[id] = Some(size);','if size == 0','|| self.active.contains_key(&id)','|| self.active.len() >= SLOTS','|| self.bytes + size > self.limit','return;', 'Geometry::upload(d, m)','self.bytes += size;', 'self.active.insert(id, g);','self.limit = self.bytes;',
'pub fn advance(', 'self.step(d, tiles, p, v, settle);','while settle && self.pending()','self.step(d, tiles, p, v, true);',
'self.stopped = true;', 'self.jobs.clear();', 'self.candidates.clear();','plan(&mut wanted, &self.costs, self.limit);','self.active.retain','self.bytes -= self.costs[*id].unwrap_or(0);','let takes = if settle { self.jobs.len() } else { 2 };','self.complete.recv()', 'self.complete.try_recv()', 'Err(TryRecvError::Empty) => break','Err(TryRecvError::Disconnected) => return self.stop()', 'self.jobs.remove(&id);','if keep[id] {','self.upload(d, id, m);','if !self.active.contains_key(&id)', 'rejected.insert(id);','if self.active.contains_key(&id) || rejected.contains(&id)', 'world::detailed_map(id, self.bake, ATLAS)','else if !self.jobs.contains(&id)','self.request.try_send(id)','Err(TrySendError::Full(_))','break','Err(TrySendError::Disconnected(_)) => return self.stop()','self.jobs.insert(id);','self.candidates = wanted;']
for s in [source,out]:
    ordered(s,*actions)
assert source[source.index('fn cost('):source.index('pub(super) struct Stream')] in out
assert out.endswith(source[source.index('pub fn pending('):])
ordered(out,'let timed = probe.is_some();','timed.then(Instant::now)','let made =','tx.send((id, m, made))','if !self.stopped {','self.report(settle, steps, began);','self.probe = None;', 'self.complete.try_recv()', 'p.row.wait_ns +=','Err(TryRecvError::Empty)', 'p.row.gen_worker +=','if !keep[id]', 'p.row.stale +=','if keep[id]', 'p.row.rejected +=','p.row.gen_inline +=','p.row.requested +=','p.row.queue_full +=')
# Independent CSV layout check against positional & captured arguments
header=out.split('const HEAD: &\'static str = "')[1].split(r'\n";')[0].replace(chr(92)+chr(10),'').split(',')
fmt=out.split('writeln!(\n            self.out,\n            "')[1].split('",')[0].split(',')
args=iter([v.strip().rstrip(',') for v in out.split('writeln!(\n            self.out,')[1].split(')?;')[0].splitlines()[2:] if v.strip()])
expr=[next(args) if x.startswith(('{}','{:')) else x for x in fmt]
assert next(args,None)==None and len(header)==len(expr)==30
layout=dict(zip(header,expr))
assert layout['disk_read_bytes']=='0' and layout['wait_us']=='us(r.wait_ns)' and layout['pending']=='u8::from(pending)'
# Existing patch does not pin policy constants. Negative controls only in memory.
accepted=[]
for x,y in [('112 * 1024','224 * 1024'),('self.jobs.len() } else { 2 }','self.jobs.len() } else { 7 }'),('sync_channel(2)','sync_channel(9)')]:
    assert source.count(x)==1 and y in p['transform'](source.replace(x,y))
    accepted.append([x,y])
run,replay,nora_py,nora=[f.read_text() for f in files[-4:]]
ordered(run,'not k.startswith((\'SKYARC_\',\'M211_\'))','if mode==\'stream\'','subprocess.run')
assert 'M211_FLIGHT' not in run
ordered(replay,'env::var("M211_FLIGHT").ok()', 'else if continuous.is_some()', 'else if trace {','(0..60)', 'continuous.as_deref().unwrap_or("A")','scene.encode(', 'serial+=1;')
ordered(nora_py,"if mode in ('stream','stages')","env['SKYARC_STREAM211']")
ordered(nora,'let serial=(frame+61) as usize;', 'scene.encode(&d,cmd,&t,&v,Some(&flight),false);','let cpu=start.elapsed()', 'cmd.wait_until_completed()')
assert 'leg("跨音速加速", 12., 7.85, false)' in a.with_name('route.rs').read_text()
assert not set(range(60)).intersection(range(234,274))
assert initial=={str(p):sha(p) for p in files}
print(json.dumps(dict(inputs=initial,copy=str(target),patched=sha(target),reverse_byte_equal=True,second_apply=again,unchanged=True,anchors=len(edits),missing_duplicate_rejections=2*len(edits),action_count=len(actions),layout=layout,accepted_mutants=accepted,default_trace=dict(arm='A',samples=60,target_overlap=0),isolated_28_continuous=dict(expected_rows=420,window_seq=[294,333],window_serial=[295,334]),nora=dict(expected_rows=690,seq='frame+60',serial='frame+61')),indent=2))
