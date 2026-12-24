"""Byte-level replay of Apple source overlays only. Never invoke shared apply."""
import difflib
from pathlib import Path
import runpy
import subprocess
import chain
import g5
import pins
from hashlib import sha256
import endpoint
import patch
from pins import D, HOST6, J, PEERS

def replay(folder,rust,final):
    folder.mkdir()
    before={}
    delta=[]
    for n,body in sorted(final.items()):
        assert Path(n).name==n
        ref=chain.A/n
        if ref.is_file():
            before[n]=ref.read_text()
            (folder/n).write_text(before[n])
        assert body.endswith('\n'),n
        delta.extend(difflib.unified_diff(before.get(n,'').splitlines(True),body.splitlines(True),
                     fromfile='a/'+n if n in before else '/dev/null',tofile='b/'+n))
    data=''.join(delta).encode()
    def apply(reverse):
        subprocess.run(['/usr/bin/patch','-p1','-F','0','-f',*(['-R','-E'] if reverse else [])],
                       cwd=folder,input=data,check=True,stdout=subprocess.DEVNULL)
        expected=before if reverse else final
        assert {f.name:f.read_bytes() for f in folder.iterdir()}=={n:s.encode() for n,s in expected.items()}
    apply(False)
    subprocess.run([rust/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout',
                    *(folder/n for n in final if n.endswith('.rs'))],check=True,stdout=subprocess.DEVNULL)
    apply(True)

def exercise(out,rust,v3,adapter,original,bare):
    gp5=D/'jobs/02/R5/G1'
    merge=runpy.run_path(str(PEERS/'V3/merge_probe.py'))['prepare']
    try: chain.before(PEERS,J/'compat/C03',host=HOST6,g1_path=gp5)
    except ValueError as e:
        assert 'GP219 anchor count 0' in str(e) and 'post: make(' in str(e),e
        print('R6 C03 + G1 R5 failed at original post anchor as expected')
    else: raise AssertionError('drifted G1 R5')
    h7=J/'compat7'
    source=h7/'C03'
    fingerprint=chain.load(source).fingerprint()
    assert fingerprint=='7e7a3dd5279f8cb8b3ff4afd2c96e25d9424dd780bce40096898c601e4c935b3'
    print('C03 R7 original fingerprint',fingerprint)
    r7=J/'receivers'
    v37=chain.load(r7/'V3')
    merge7=runpy.run_path(str(r7/'V3/merge_probe.py'))['prepare']
    for n in ('V1/c04b219.rs','V1/v219.rs','V3/indirect.rs','V3/v3_core.rs'):
        assert (r7/n).read_bytes()==(PEERS/n).read_bytes()
    use=runpy.run_path(str(h7/'I2/use_patch.py'))['transform']
    for key,base,host in [('C5-G3',original,chain.HOST),('C6-off',bare,HOST6),
        ('C7-off',chain.before(r7,source,host=h7,with_g1=False),h7),
        ('C7-G3',chain.before(r7,source,host=h7),h7),
        ('C7-G5',chain.before(r7,source,host=h7,g1_path=gp5),h7)]:
        writer,merger=(v37,merge7) if key.startswith('C7') else (v3,merge)
        for mode in ('VA','VM','VB'):
            src=base.copy()
            if mode=='VB':
                if key=='C7-G5':
                    try: adapter(src)
                    except ValueError as err: assert 'main terrain differs from 218' in str(err)
                    else: raise AssertionError('changed legacy gate')
                    for before,after in [('gp.fine(', 'gp.drift('),('0..m.cut','1..m.cut')]:
                        try: g5.plan({**src,'scene.rs':src['scene.rs'].replace(before,after)})
                        except ValueError: pass
                        else: raise AssertionError('unknown scene')
                    src.update(g5.plan(src))
                    print(key,'R6 adapter rejected; exact optional V2 overlay only, G1 intact')
                else:
                    src.update(adapter(src))
                src.update({n:(J/n).read_text() for n in patch.SOURCES})
                if key.startswith('C7'):
                    delta=J/('minimal-c7-off.patch' if 'off' in key else 'minimal-c7-gp.patch')
                    patch_check(out/(key+'-delta'),base,src,delta)
            if key=='C7-G3':
                assert pins.read(J/('receivers/V3/c03-r7/before-'+mode+'.sha256'))=={
                    n:sha256(value.encode()).hexdigest() for n,value in src.items()}
            extra,edits=merger(src.__getitem__) if mode=='VM' else writer.prepare(src.__getitem__,mode=='VB')
            final=chain.finish({**src,**extra,**edits},host)
            if key=='C7-G3' and mode=='VB':
                patch_check(out/'C7-V3-delta',src,{**src,**extra,**edits},J/'receivers/V3/c03-r7/minimal-vb.patch')
                print('V3 R7 preimages and actual VB delta agree byte-for-byte')
            if key.startswith('C7'):
                assert 'meta["lab"]["seal_version"].as_u64() != Some(2)' in extra['v3.rs']
            if mode=='VB':
                assert 'full_instance,proposal_executed' in extra['v3_vb.rs']
                assert '.v3_indirect(e, s.first..s.first + s.count, &full, i, offset)' in extra['v3_vb.rs']
                assert extra['v3_vb.rs'].count('.v3_indirect(')==1
                assert final['scene.rs'].count('self.hiz_observe219(')==1
                if key=='C7-G5':
                    terrain=patch._terrain(final['scene.rs'])
                    assert terrain==patch._terrain(base['scene.rs']) and terrain.count(g5.TELEMETRY)==1
                    assert final['scene.rs'].count(g5.TELEMETRY)==base['scene.rs'].count(g5.TELEMETRY)==2
            term=endpoint.block(final['mod.rs'])
            assert endpoint.one(term,'geometry::v219::finish();')<endpoint.one(term,'lab218::close_part("V1", v1_ok);')<endpoint.one(term,'self.gpu.finalize_v3(v1_ok);')<endpoint.one(term,'lab218::trial_closed();')
            assert final['mod.rs'].count('lab218::trial_closed();')==1
            assert final['render.rs'].count('lab218::close_part("V3", valid);')==1
            assert final['pipeline.rs'].count('gp219: None,')==int('off' not in key)
            assert ('v3_merge.rs' in final)==(mode=='VM')
            assert ('v3_vb.rs' in final)==('hiz219.rs' in final)==(mode=='VB')
            assert 'EDGE_ENABLED: bool = false' in final['v219.rs']
            if not key.startswith('C5'):
                for name,marks in [('pipeline.rs',['seq219: 0,','gen219: 0,',
                       'p.seq219 = super::lab218::next_programs_seq();','p.gen219 = super::lab218::build_gen();']),
                    ('scene.rs',['self.experiment218.seq = pipes.seq219;', 'self.experiment218.gen = pipes.gen219;',
                                 'super::lab218::note_use(&self.experiment218);'])]:
                    for mark in marks:
                        assert final[name].count(mark)==base[name].count(mark)==1,mark
            if key.startswith('C7'):
                assert 'use_line("encoded", s, "")' in final['lab218.rs']
                assert 'lab218::use_submitted(' not in final['render.rs']
                observed=use(final['render.rs'])
                assert use(observed,True)==final['render.rs']
                assert observed.index('t.committed219();')<observed.index('lab218::use_submitted(')
                assert observed.count('lab218::use_submitted(')==1
                assert observed.count('lab218::use_dropped(')==1
                assert observed.count('lab218::installed(')==1
                probe=out/(key+'-'+mode+'-use.rs')
                probe.write_text(observed)
                subprocess.run([rust/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout',
                                probe],check=True,stdout=subprocess.DEVNULL)
                print(key,mode,'optional I2 R7 install/drop/commit overlay parsed, inverse exact')
            replay(out/(key+'-'+mode),rust,final)
            print(key,mode,'Apple overlays forward + reverse exact, parsed, one endpoint; encoded only')
        if key in ('C6-off','C7-G5'):
            folder=out/(key+'-registry')
            folder.mkdir()
            endpoint.exercise(endpoint.fixture(folder,rust,base,final,writer,r7 if key.startswith('C7') else PEERS),'R6',folder)

def patch_check(folder,base,expected,delta):
    apple=folder/patch.APPLE
    apple.mkdir(parents=True)
    for name,body in base.items(): (apple/name).write_text(body)
    for reverse in (False,True):
        subprocess.run(['/usr/bin/patch','-p1','-F','0','-f',*(['-R','-E'] if reverse else []),'-i',delta],
                       cwd=folder,check=True,stdout=subprocess.DEVNULL)
        assert {p.name:p.read_bytes() for p in apple.iterdir()}=={
               n:v.encode() for n,v in (base if reverse else expected).items()}
