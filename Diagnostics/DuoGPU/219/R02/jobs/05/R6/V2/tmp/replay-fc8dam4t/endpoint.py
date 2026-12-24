"""Extract the actual R6 finalizers and C03 close registry into a CPU double.
No host client is executed. Only pure guards see synthetic input numbers."""
import ast
import json
import runpy
import subprocess
from types import SimpleNamespace
import chain
import collector_profile
from pins import J, PEERS, OLD

def one(src,token):
    if src.count(token)!=1:
        raise ValueError('unique anchor required '+token)
    return src.index(token)

def block(src):
    begin=one(src,'                if t.finished(now) {')
    end=src.index('\n                }',begin)+18
    result=src[begin:end]
    assert result.endswith('}') and one(result,'lab218::trial_closed();')<one(result,'self.action(Action::Home);')
    return result

def fixture(out, rust, before, final, v3):
    v1=chain.load(PEERS/'V1')
    for trial in [before['trial.rs'],final['trial.rs']]:
        assert v1.check_grace(trial)==v3.check_grace(trial)==800
        for invalid in [trial.replace('from_millis(800)','from_millis(799)'),
                        trial.replace('match self.flush()', 'match self.other_flush()')]:
            for check in [v1.check_grace,v3.check_grace]:
                try: check(invalid)
                except ValueError: continue
                raise AssertionError('accepted grace or flush drift')
    print('Trial::finished: 800 ms structure intact before/after motion, 8 drift cases rejected')
    single=block(v1.finish_hook(before['mod.rs'],before['trial.rs']))
    joint=block(final['mod.rs'])
    render=final['render.rs']
    finish=render[one(render,'    pub(super) fn finalize_v3('):one(render,'    pub(super) fn abort_v3(')]
    reg='lab218::close_part("V1", v1_ok);'
    for text in (single,joint):
        assert one(text,'geometry::v219::finish();')<one(text,reg)<one(text,'lab218::trial_closed();')
    assert joint.index(reg)<one(joint,'self.gpu.finalize_v3(v1_ok);')<joint.index('lab218::trial_closed();')
    assert one(finish,'V219 closed valid=')<one(finish,'lab218::close_part("V3", valid);')
    assert (final['mod.rs']+render).count('lab218::close_part(')==2
    assert 'missing final presentation callback 690' in final['v3_close.rs']
    assert 't[20] != "1"' in final['v3_close.rs']
    lab=final['lab218.rs']
    registry=lab[one(lab,'type Artifact = (String, u64, u32);'):one(lab,'// --- map settle hand-off')]
    close=final['v3_close.rs']
    callback=close[one(close,'        let serial = (i + 1).to_string();'):one(close,'        submit = sub;')]
    text=(J/'endpoint.rs.in').read_text()
    for key,value in [('REGISTRY',registry),('SINGLE',single),('JOINT',joint),('FINALIZE',finish),('CALLBACK',callback)]:
        token='/* '+key+' */'
        one(text,token)
        text=text.replace(token,value)
        (out/(key+'.rs.txt')).write_text(value)
    (out/'endpoint.rs').write_text(text)
    subprocess.run([rust/'rustc','--edition=2021','endpoint.rs','-o','endpoint'],cwd=out,check=True)
    def run(*args):
        return subprocess.run([out/'endpoint',*args],cwd=out,stderr=subprocess.PIPE,check=True).stderr
    assert not run('callbacks')
    print('V3 callback predicate: displayed and delivered-zero positives, 7 bad records rejected')
    return run

def collectors(profile):
    i2=chain.load(chain.HOST/'I2')
    nora,flight=[i2.transform(n,(chain.B/n).read_text()) for n in [i2.NORA,i2.FLIGHT]]
    via=runpy.run_path(str(PEERS/'V3/host_hooks.py'))
    nora,flight=via['forward'](nora,flight)
    assert '--v3-hiz' in flight and '--v3-proof' in nora
    transforms=[runpy.run_path(str(chain.HOST/'I2/ledger_patch.py'))['after_flush'],
                runpy.run_path(str(PEERS/'V1/collector.py'))['after_flush'],via['after_flush']]
    for label,cook in zip(['I2','V1','V3'],transforms):
        cooked=cook(flight,c03=int(profile[1])) if label=='V3' else cook(flight)
        # Never execute the host program. Interpret only the pure receipt functions.
        strict=collector_profile.bind(cooked,profile)
        try: collector_profile.bind(strict,profile)
        except ValueError: pass
        else: raise AssertionError('allowed duplicate profile')
        # The raw I2 R5 collector cannot consume an R6 registry without the
        # compatibility edit. Check both the source and the installed profile.
        module=ast.parse(strict)
        allow={'barrier','_v_prefix','_v219_only','ledger_json','_i2_check','_i2_receipt',
               'ledger_receipt','ledger_state','ledger_variant','ledger_artifacts'}
        module.body=[f for f in module.body if isinstance(f,ast.FunctionDef) and f.name in allow]
        scope={}
        exec(compile(module,'offline-'+label,'exec'),scope)
        for again in transforms:
            try: again(cooked)
            except (RuntimeError,ValueError): continue
            raise AssertionError('collector layered twice')
        native=ast.parse(cooked)
        native.body=[f for f in native.body if isinstance(f,ast.FunctionDef) and f.name in allow]
        base={}
        exec(compile(native,'offline-original-'+label,'exec'),base)
        yield label,scope['ledger_receipt'],base['ledger_receipt']

def exercise(run,profile):
    wanted='0123456789abcdef'
    good=run('joint','VO','proof')
    print(profile,'CPU joint output',good.decode().rstrip())
    private=b'V219 closed valid=true\n'
    prefix,public=good.split(private)
    assert public.startswith(b'Duo219 closed ')
    state=json.loads(public[14:])
    assert [p['name'] for p in state['parts']]==['V1','V3']
    def mutate(**changes):
        return prefix+private+b'Duo219 closed '+json.dumps({**state,**changes}).encode()+b'\n'
    old=runpy.run_path(str(OLD/'V3/host_hooks.py'))
    assert old['barrier']((prefix+private).decode().splitlines(),'nora-stages','cpu6',1)[0]
    print('R5 prefix-only false acceptance reproduced')
    assert b'V219 closed' not in run('joint','A')
    assert ('unexpected' in state)==(profile=='R6')
    for label,guard,base in collectors(profile):
        opts=SimpleNamespace(arm='VO',mode='nora-stages',v3_proof=True,v3_hiz=True,v3_c03_revision=int(profile[1]))
        if profile=='R6' and label=='I2':
            try: base(good,opts,'cpu6',14,15)
            except ValueError as e:
                assert 'Wrong public close fields' in str(e)
                print('R5 I2 strict original rejected R6 unexpected field, profile required')
            else: raise AssertionError('R5 shape changed')
        else:
            assert base(good,opts,'cpu6',14,15)[0]==wanted
            assert base(prefix+private,opts,'cpu6',13,15)==(None,15)
        for arm in ['VS','VO']:
            for args in [(arm,),('joint',arm)]:
                plain=SimpleNamespace(arm=arm,mode=opts.mode)
                assert guard(run(*args),plain,'cpu6',3)[0]==wanted
        assert guard(prefix,opts,'cpu6',10)==(None,15)
        assert guard(prefix+private,opts,'cpu6',13,15)==(None,15)
        assert guard(good,opts,'cpu6',14.99,15)[0]==wanted
        bad=[run('joint','VO','proof',tag) for tag in ['bad1','bad3','duplicate','late','missing','other']]
        bad.extend([prefix+public+private,good+public,good+private,prefix+private,good[:-1],
                    mutate(valid=False),mutate(missing=['V3']),mutate(duplicate=['V1']),
                    mutate(late=['V1']),mutate(registered=1),mutate(expected=['V1']),
                    mutate(lock='poisoned'),mutate(schema=1),mutate(actual='VS'),mutate(requested='VS'),
                    mutate(seal='bad'),mutate(parts=state['parts'][:1]),mutate(parts=[state['parts'][0]]*2),
                    good.replace(b'rows=690',b'rows=689'),good.replace(b'run=cpu6',b'run=other')])
        bad.extend([mutate(unexpected=['X']),mutate(unexpected=None),mutate(unknown=[]),
                    mutate(parts=state['parts'][::-1]),mutate(expected=state['expected'][::-1]),
                    mutate(registered=True),mutate(schema=True),mutate(schema=3)])
        opposite=dict(state)
        if profile=='R6': del opposite['unexpected']
        else: opposite['unexpected']=[]
        bad.append(prefix+private+b'Duo219 closed '+json.dumps(opposite).encode()+b'\n')
        cases=[(x,14,True) for x in bad]+[(good,15,False),(good,16,True)]
        for i,(data,now,exited) in enumerate(cases):
            try: guard(data,opts,'cpu6',now,15,exited)
            except (ValueError,RuntimeError,TimeoutError): continue
            raise AssertionError((label,i,data))
        print(label,'embedded guard: VS/VO solo and joint + proof, shared synthetic deadline, rejected',len(cases),'bad receipts and all duplicate installations')
