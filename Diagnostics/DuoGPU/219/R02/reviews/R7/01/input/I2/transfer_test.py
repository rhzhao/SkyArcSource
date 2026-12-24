"""CPU-only transfer tests, including the real polling loop with a fake clock and process."""
from pathlib import Path
import tempfile, json,os,subprocess
from unittest.mock import patch as mock
from r5_test import fixture,reject,MAN
import map_test as T
import binding as B
import map_replay as R

M=T.MAP
HERE=T.HERE


def run_case(d,nested,code,kind='end',detach=False,entry='flight'):
    meta,ev=fixture(entry)
    meta['stop']='pending'
    text=T.log(ev).encode()
    end=T.log([ev[-1]]).encode()
    failure=b'Metal submission error 7\n'
    if kind in ('prefix','bad-commit','missing-raw'):
        text=failure+text
    if kind=='duplicate':
        text+=end
    if kind=='foreign':
        text+=end.replace(meta['run'].encode(),b'map-foreign')
    if kind=='conflict':
        text+=end.replace(b'idle',b'observed')
    events=[]
    class Proc:
        def __init__(self,stdout):
            self.f=stdout
            stdout.write(text if kind not in ('torn','racing') else text[:-7])
            stdout.flush()
        def poll(self):
            events.append('poll')
            if kind=='racing' and events.count('poll')==1:
                self.f.write(text[-7:])
                self.f.flush()
            if kind in ('exit-error','exit-duplicate','partial-end') and events.count('poll')==1:
                self.f.write({'exit-error':failure,'exit-duplicate':end,'partial-end':end[:-4]}[kind])
                self.f.flush()
            return None if detach else code
        def terminate(self):
            events.append('terminate')
        def wait(self,timeout):
            events.append('wait')
            if kind=='wait-error':
                self.f.write(failure)
                self.f.flush()
            return code
    def create(*args,**kw):
        return Proc(kw['stdout'])
    def transfer(argv,check):
        assert check and not (d/'complete.json').exists()
        state=json.loads((d/'run.json').read_text())
        assert state['stop']==state['console']['end']=='idle'
        assert state['console']['exit_code']==code
        events.append('pull')
        T.device_pair(meta,ev,d)
        if kind=='bad-commit':
            p=d/'device'/M['COMMIT']
            p.write_text(json.dumps(dict(json.loads(p.read_text()),stop='invalid')))
        if nested:
            folder=d/'device'
            sub=folder/meta['run']
            sub.mkdir()
            for name in (M['RAW'],M['COMMIT']):
                (folder/name).rename(sub/name)
        if kind=='missing-raw':
            (d/'device'/(meta['run'] if nested else '')/M['RAW']).unlink()
    helpers={'duo':lambda:('mock','pin'),'device_build':lambda _:223}
    with mock.object(subprocess,'Popen',side_effect=create),mock.object(subprocess,'run',side_effect=transfer), \
            mock('time.sleep',side_effect=AssertionError),mock('time.monotonic',return_value=1):
        result=M['collect'](helpers,'mock','pin',meta,d)
    good=type(code) is int and code==0 and kind not in ('prefix','exit-error','wait-error')
    if kind in ('duplicate','conflict','foreign','exit-duplicate','partial-end','torn'):
        assert meta['stop'] is None and result['stop'] is None and not result['handoff_confirmed']

        assert not (d/'complete.json').exists() and 'pull' not in events
        assert meta['console']['end'] is None and meta['console']['exit_code']==code and result['status']=='incomplete'
        return
    assert events.count('pull')==1 and meta['stop']=='idle'
    assert meta['console']==dict(end='idle',exit_code=code,detached=detach)
    if kind in ('bad-commit','missing-raw'):
        assert 'error' in meta and result['status']=='incomplete' and not result['handoff_confirmed']
        assert not (d/'complete.json').exists() and 'Console error: Metal submission error' in result['errors']
        reject(M['offline'],d)
        return
    assert M['offline'](d)==result
    report=R.replay(d)
    assert report['export']['independent']['commit_verified'] is True
    assert report['export']['console_exit']==meta['console']
    assert report['export']['qualified_source'] is good
    assert result['handoff_confirmed'] is good
    assert result['status']==('settled_short' if good else 'incomplete')
    assert not report['acceptance'] and not result['flight_eligible']
    receipt=json.loads((d/'complete.json').read_text())
    prefix='device/'+(meta['run']+'/' if nested else '')
    assert {k for k in receipt['hashes'] if k.startswith('device/')}=={prefix+M['RAW'],prefix+M['COMMIT']}
    args=(d,d.parent/'manifest','strict',meta['run'],223)
    if kind in ('prefix','exit-error','wait-error'):
        assert result['stop']==result['console']['end']=='idle'
        assert 'Console error: Metal submission error' in result['errors']
        assert report['export']['runtime_flags']==['Metal submission error']
    if good:
        assert B.bind(*args)['all_displayed'] is True
    else:
        reject(B.bind,*args)
    return meta


def controls(tmp):
    for nested in (False,True):
        for first,second in ((0,0),(9,0),(0,9)):
            with tempfile.TemporaryDirectory(dir=tmp) as flight,tempfile.TemporaryDirectory(dir=tmp) as cold:
                f,c=Path(flight),Path(cold)
                run_case(f,nested,first)
                run_case(c,not nested,second,entry='cold')
                if first or second:
                    reject(M['pair'],f,c)
                else:
                    assert M['pair'](f,c)['full60'] is False
        print('Mixed flight / cold layout pair retained only when both exits zero',nested)
        for code,kind,detach in [(0,'end',False),(7,'end',False),(7,'torn',False),
                                    (0,'torn',False),(9,'racing',False),(0,'racing',False),
                                    (-15,'end',True),(0,'end',True)]:
            with tempfile.TemporaryDirectory(dir=tmp) as path:
                run_case(Path(path),nested,code,kind,detach)
        for kind in ('prefix','exit-error','wait-error','duplicate','conflict','foreign','exit-duplicate','partial-end','bad-commit','missing-raw'):
            with tempfile.TemporaryDirectory(dir=tmp) as path:
                run_case(Path(path),nested,0,kind,kind=='wait-error')
        with tempfile.TemporaryDirectory(dir=tmp) as path:
            run_case(Path(path),nested,-15,'duplicate',True)
        for kind in ('prefix','exit-error'):
            with tempfile.TemporaryDirectory(dir=tmp) as flight,tempfile.TemporaryDirectory(dir=tmp) as cold:
                f,c=Path(flight),Path(cold)
                run_case(f,nested,0,kind)
                run_case(c,not nested,0,entry='cold')
                reject(M['pair'],f,c)
        with tempfile.TemporaryDirectory(dir=tmp) as path:
            run_case(Path(path),nested,7,'prefix')
        print('Host prefix / exit / wait error kept original end but denied pairing. Wrong commitment or missing raw on failed runs remained unsealed. Conflicting, foreign, duplicate or partial end rejected',nested)
        for fault in ('extra','mix','missing','foreign','cross','hard','soft','linked-folder','deep',
                      'changed','other-run','side','partial','prefix','nested-instead'):
            with tempfile.TemporaryDirectory(dir=tmp) as path:
                d=Path(path)
                meta=run_case(d,nested,0)
                root=d/'device'
                leaf=M['pair_folder'](d,meta)
                run=meta['run']
                real=leaf/M['RAW']
                mark=leaf/M['COMMIT']
                if fault=='extra': (leaf/'.extra').touch()
                if fault=='mix':
                    if nested: (root/M['RAW']).write_bytes(real.read_bytes())
                    else: (root/run).mkdir()
                if fault=='missing': mark.unlink()
                if fault=='foreign': (root/'map-other').mkdir()
                if fault=='cross':
                    if nested: real.rename(root/M['RAW'])
                    else:
                        (root/run).mkdir()
                        real.rename(root/run/M['RAW'])
                if fault=='hard':
                    os.link(real,tmp/'linked')
                if fault=='soft':
                    real.rename(tmp/'source')
                    real.symlink_to(tmp/'source')
                if fault=='linked-folder':
                    leaf.rename(tmp/'external')
                    leaf.symlink_to(tmp/'external')
                if fault=='deep':
                    (leaf/run).mkdir()
                    real.rename(leaf/run/M['RAW'])
                    mark.rename(leaf/run/M['COMMIT'])
                    if not nested:
                        (leaf/run/run).mkdir()
                if fault=='changed': real.write_bytes(real.read_bytes()+b'\n')
                if fault=='other-run':
                    state=json.loads(mark.read_text())
                    mark.write_text(json.dumps(dict(state,run='map-other')))
                if fault=='side': (root/'.DS_Store').touch()
                if fault=='partial': (leaf/'map219.jsonl.part').touch()
                if fault=='prefix':
                    leaf.rename(tmp/'prefix')
                    root.mkdir(exist_ok=True)
                    (tmp/'prefix').rename(root/(run+'-old'))
                if fault=='nested-instead':
                    if nested:
                        real.rename(root/M['RAW'])
                        mark.rename(root/M['COMMIT'])
                        leaf.rmdir()
                    else:
                        (root/run).mkdir()
                        real.rename(root/run/M['RAW'])
                        mark.rename(root/run/M['COMMIT'])
                    M['check_pair'](d,meta)   # valid layout but different committed paths
                else:
                    reject(M['check_pair'],d,meta)
                reject(M['offline'],d)
                reject(R.replay,d)
                # Different temporary names for the other layout.
                if fault in ('hard','soft','linked-folder'):
                    tmp=tmp/('next-'+fault)
                    tmp.mkdir()
                    (tmp/'manifest').write_bytes(MAN)
        print('Nested' if nested else 'Flat','8 poll paths and 15 inventory mutations rejected as required')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as t:
        tmp=Path(t)
        (tmp/'manifest').write_bytes(MAN)
        controls(tmp)
