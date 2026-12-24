"""Mutation checks for frozen R7 I2 + V3 on a synthetic 690-frame directory."""
from types import SimpleNamespace
from copy import deepcopy
from pathlib import Path
import subprocess
from host_hooks import guard
from test_record import bound_trace
from static_check import D,OUT


def check(data,run,seal,vb,merge):
    gate=guard()
    raw=bound_trace(data,run=run,seal=seal,version=6)
    state=gate['ledger_state'](raw)
    opts=SimpleNamespace(mode='nora-stages',arm='VO',v3_proof=True,v3_hiz=vb,v3_merge=merge,v3_c03_revision=6)
    variant=gate['ledger_variant'](opts)[0]
    verify=gate['ledger_files']
    verify(data,opts,run,seal,state)
    # Independent streaming model, fed only from locally generated CPU rows.
    expected={x['file']:(x['bytes'],x['crc32']) for x in state['parts'][1]['artifacts']}
    assert expected
    rows=subprocess.check_output([OUT/'artifact-fixture',data,run,seal,variant],text=True).splitlines()
    actual=[row.split(',') for row in rows]
    assert len(actual)==len(expected) and {f:(int(n),h) for f,n,h in actual}==expected
    cases=[]
    def bad(obj,label,*,label_run=run):
        try:verify(data,opts,label_run,seal,obj)
        except ValueError:cases.append(label)
        else:raise AssertionError('accepted '+label)
    bad(dict(state,parts=[]),'missing parts')
    bad(dict(state,seal='0'*16),'seal mismatch')
    bad(state,'wrong run',label_run='other')
    bad(dict(state,parts=state['parts'][::-1]),'wrong owners')
    bad(dict(state,unexpected=['V3']),'unexpected')
    bad({k:v for k,v in state.items() if k!='unexpected'},'version')
    for owner,part in enumerate(state['parts']):
        def change():
            obj=deepcopy(state)
            return obj,obj['parts'][owner]['artifacts']
        obj,ls=change()
        ls.clear()
        bad(obj,part['name']+' empty')
        for i,original in enumerate(part['artifacts']):
            file=original['file']
            for action in ('missing','duplicate','wrong owner','bad count','bad CRC','boolean count'):
                obj,ls=change()
                if action=='missing':ls.pop(i)
                if action=='duplicate':ls.append(ls[i])
                if action=='wrong owner':ls[i]['file']=state['parts'][1-owner]['artifacts'][0]['file']
                if action=='bad count':ls[i]['bytes']+=1
                if action=='bad CRC':ls[i]['crc32']=f"{int(ls[i]['crc32'],16)^1:08x}"
                if action=='boolean count':ls[i]['bytes']=True
                bad(obj,file+' '+action)
            target=data/file
            old=target.read_bytes()
            try:
                target.write_bytes(bytes([old[0]^1])+old[1:])
                bad(state,file+' same size replacement')
            finally:target.write_bytes(old)
    verify(data,opts,run,seal,state)
    print(variant,'V3 streaming length and CRC match',len(actual),'files;',len(cases),'invalid bindings rejected')


def build():
    deps=next((D/'target').glob('native-*/release/build'))
    src=Path(__file__).with_name('artifact_cpu.rs')
    lib=sorted((deps/'flate2').glob('*/out/lib*.rlib'))[0]
    cmd=['rustc','--edition','2021',src,'--extern','flate2='+str(lib)]
    for d in deps.glob('*/*/out'):cmd+=['-L','dependency='+str(d)]
    subprocess.run(cmd+['-o',OUT/'artifact-fixture'],check=True)
    subprocess.run(cmd+['--test','-o',OUT/'artifact-tests'],check=True)
    subprocess.run([OUT/'artifact-tests'],check=True)
