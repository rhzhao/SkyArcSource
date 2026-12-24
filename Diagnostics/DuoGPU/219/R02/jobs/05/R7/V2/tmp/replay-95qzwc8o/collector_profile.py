"""Offline fixed VO/VS source, one explicitly pinned receiver. No host launch."""
import ast
import runpy
import pins

OWNERS={'V1':'V1/collector.py','V3':'V3/host_hooks.py'}

def wiring(owner, *, c03, merge=False):
    if owner not in OWNERS or type(c03) is not int or c03 not in (5,6) or type(merge) is not bool:
        raise ValueError('require one R7 owner and explicit integer C03 protocol')
    # Verify before importing either owner. The old originals are fault fixtures only.
    pins.verify()
    home=pins.J/'receivers'
    v3=runpy.run_path(str(home/OWNERS['V3']))
    i2=pins.HOST6/'I2'
    nora,flight=v3['forward']((i2/'duo-nora.py').read_text(),
        (i2/'full/platform/Apple/duo-flight.py').read_text(),merge=merge)
    receiver=runpy.run_path(str(home/OWNERS[owner]))
    text=receiver['after_flush'](flight,c03=c03)
    inspect_record(text,c03)
    return nora,flight,text

def inspect_record(text,c03):
    tree=ast.parse(text)
    items=[f for f in tree.body if isinstance(f,ast.FunctionDef)]
    for name in ('record','ledger_receipt','ledger_files','ledger_state'):
        if sum(f.name==name for f in items)!=1:
            raise ValueError('missing or layered '+name)
    record=next(f for f in items if f.name=='record')
    blocks=[n for n in ast.walk(record) if isinstance(n,ast.Try) and n.finalbody]
    if len(blocks)!=1: raise ValueError('expected one cleanup')
    body=ast.get_source_segment(text,record)
    tail=ast.get_source_segment(text,blocks[0].finalbody[-1])
    if tail.count('console_status=proc.wait(timeout=15)')!=1:
        raise ValueError('wait result not retained')
    pos=-1
    for mark in (f'if ledger: opts.v3_c03_revision={c03}','ledger_receipt(snapshot',
                 "'device', 'copy', 'from'",'ledger_receipt(tail','ledger_state(tail)',
                 'console_status=proc.poll()','console_status=proc.wait(timeout=15)',
                 'final=log.read_bytes()','type(console_status) is not int or console_status!=0',
                 'ledger_receipt(final,','ledger_state(final)','return console_status'):
        if body.count(mark)!=1 or body.index(mark)<=pos:
            raise ValueError('invalid cleanup order '+mark)
        pos=body.index(mark)

def bound_inventory(raw,data,opts,run,*,c03,status):
    """Additional offline V-B file binding. Never certifies file semantics or elapsed time."""
    if (type(status) is not int or status!=0 or type(c03) is not int or c03 not in (5,6)
            or type(getattr(opts,'v3_c03_revision',None)) is not int or opts.v3_c03_revision!=c03
            or opts.mode!='nora-stages' or opts.arm!='VO' or opts.v3_proof is not True
            or opts.v3_hiz is not True or getattr(opts,'v3_merge',False) is not False
            or type(opts.quality) is not int or opts.quality!=1
            or type(opts.period) is not int or opts.period not in (0,1)):
        raise ValueError('require successful fixed Standard V-B and matching revision')
    root=pins.J
    if pins.digest(root/'compat.sha256')!=pins.COMPAT:
        raise ValueError('untrusted receiver list')
    manifest=pins.read(root/'compat.sha256')
    names=('receivers/V1/collector.py','compat7/I2/ledger_guard.py')
    pins.check(root,{name:manifest[name] for name in names})
    for name in names:
        guard=runpy.run_path(str(root/name))
        seal,_=guard['ledger_receipt'](raw,opts,run,0,exited=True)
        if seal is None: raise ValueError('unfinished public close')
        state=guard['ledger_state'](raw)
        if not state['parts'] or not all(p['artifacts'] for p in state['parts']):
            raise ValueError('no per-file binding')
        guard['ledger_files'](data,opts,run,seal,state)
    return seal
