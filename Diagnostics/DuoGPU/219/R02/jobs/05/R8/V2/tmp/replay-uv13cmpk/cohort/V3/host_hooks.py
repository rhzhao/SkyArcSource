"""Optional I2 handoff. Pure text only; no writes, launch or device access."""
from hashlib import sha256
from pathlib import Path
import inspect
import runpy
from types import SimpleNamespace

I2=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R5/01/input/I2')
PINS={
    'patch.py':'0f2f70fd256e0ed02706b32e532a55fbacd8a882667c44d6eea379a83513b5e3',
    'ledger_patch.py':'c829709b46cb5990e5ce60b496d8289bf419e8ddd96cf7ac7c936da249f9cc4f',
    'ledger_guard.py':'4346267252c4870e463addb17fc0ec9cd274060d1d8d027d5123911160b465b8',
    'duo-nora.py':'08d61f096fc3b4528642db1919589d4d3e4c874003ea90c0d0fd3eb74daa9fd1',
}


def pinned(name):
    p=I2/name
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=PINS[name]:
        raise ValueError('I2 drift '+name)
    return p


def one(src,anchor,replacement):
    if src.count(anchor)!=1:
        raise ValueError('I2 argument forwarding anchor drift')
    return src.replace(anchor,replacement)


def forward(nora_source, flight_source, *, merge=False):
    """I2 owner may apply to its *already transformed* strings in a diagnostic clone."""
    if nora_source!=pinned('duo-nora.py').read_text() or type(merge) is not bool:
        raise ValueError('expected I2 R5 and explicit VM build choice')
    if '--v3-proof' in nora_source or '--v3-proof' in flight_source:
        raise ValueError('V3 already forwarded')
    parse='    opts=parser.parse_args()'
    nora_source=one(nora_source, parse, """    parser.add_argument('--v3-proof',action='store_true')
    parser.add_argument('--v3-hiz',action='store_true')
    opts=parser.parse_args()
    if (opts.v3_proof or opts.v3_hiz) and (
            not opts.v3_proof or opts.mode!='nora-stages' or opts.arm!='VO' or
            opts.recover_run or opts.offline):
        parser.error('V3 requires nora-stages VO --v3-proof and a fresh run')""")
    # VM is a separate source variant. No new app switch.
    nora_source=one(nora_source,parse,parse+'\n    opts.v3_merge='+str(merge)+' and opts.v3_proof')
    nora_source=one(nora_source,'            opts.recover_run or opts.offline):',
                    '            opts.recover_run or opts.offline or (opts.v3_merge and opts.v3_hiz)):')
    select="        args += ['--experiment219', opts.arm]"
    flight_source=one(flight_source,select,select+"""
        if getattr(opts,'v3_proof',False):
            if opts.mode!='nora-stages' or opts.arm!='VO':
                raise ValueError('V3 only supports VO stages')
            args.append('--v3-proof')
            if getattr(opts,'v3_hiz',False):
                args.append('--v3-hiz')""")
    return nora_source,flight_source


def _embedded_receipt(raw,opts,run,now,expires=None,exited=False):
    """Embedded beside I2. Treat a public terminal as an exact, ordered verdict."""
    if not isinstance(raw,bytes) or len(raw)>4194304:
        raise ValueError('invalid console size')
    if any(type(getattr(opts,k,False)) is not bool for k in ('v3_proof','v3_hiz','v3_merge')):
        raise ValueError('bad proof flag')
    errors=(b'Duo save error',b'Duo photo error',b'Duo219 stale',b'Metal submission error',
            b'Metal render target allocation failed',b'V3 INVALID',b'V1 invalid',
            b'V1 staging rejected',b'V1 receipt unavailable',b'V1 plan rejected',
            b'Duo capture allocation failed')
    if any(key in raw for key in errors):
        raise RuntimeError('V219 error precedes collection')
    try:
        seal,deadline=_i2_receipt(raw,opts,run,now,expires,exited)
    except (TypeError,KeyError,AttributeError) as e:
        raise ValueError('malformed terminal field') from e
    if seal is not None:
        state=ledger_state(raw)
        revision=getattr(opts,'v3_c03_revision',None)
        if revision is not None and (type(revision) is not int or revision!=(6 if 'unexpected' in state else 5)):
            raise RuntimeError('wrong C03 terminal revision')
        if deadline is None:
            deadline=now+5
        expected=['V1','V3'] if getattr(opts,'v3_proof',False) else ['V1']
        if state['expected']!=expected or [p['name'] for p in state['parts']]!=expected:
            raise RuntimeError('wrong V registration order')
    return seal,deadline


def guard_source():
    # Give the prefix-only predicate a private name. No caller may collect on V219 alone.
    source=pinned('ledger_guard.py').read_text()
    source=one(source,'def barrier(', 'def _v_prefix(')
    source=one(source,'ready,deadline=barrier(', 'ready,deadline=_v_prefix(')
    source=one(source,'def ledger_receipt(', 'def _i2_receipt(')
    # C03 R6 extends schema 2 with an explicit unexpected-part set.
    key="set(state)!=set('schema valid lock registered expected missing duplicate late parts requested actual seal'.split())"
    source=one(source,key,"(set(state)-{'unexpected'})!="+key.split("!=",1)[1]+" or state.get('unexpected',[])!=[]")
    wrapper=one(inspect.getsource(_embedded_receipt),'def _embedded_receipt(', 'def ledger_receipt(')
    return source+'\n\n'+wrapper


def ledger_receipt(raw,opts,run,now,expires=None,exited=False):
    return guard()['ledger_receipt'](raw,opts,run,now,expires,exited)


def guard():
    scope={}
    exec(compile(guard_source(),'frozen-I2-plus-V3','exec'),scope)
    return scope


def barrier(text,mode,run,now,expires=None,exited=False,*,arm,proof=False,hiz=False,merge=False,c03=None):
    """Raw cumulative bytes or text including LF. Numeric steps supplied by caller."""
    opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,v3_hiz=hiz,v3_merge=merge,v3_c03_revision=c03)
    raw=text.encode() if isinstance(text,str) else text
    seal,deadline=ledger_receipt(raw,opts,run,now,expires,exited)
    return seal is not None,deadline


def after_flush(flight,*,c03=None):
    """Single text transformation only. Never calls record, apply or change."""
    if 'def ledger_receipt(' in flight or 'V219 closed' in flight or 'def barrier(' in flight:
        raise ValueError('duplicate collector')
    if c03 is not None and (type(c03) is not int or c03 not in (5,6)):
        raise ValueError('unsupported C03 revision')
    pinned('patch.py')
    guard_text=pinned('ledger_guard.py').read_text()
    transform=runpy.run_path(str(pinned('ledger_patch.py')))['transform']
    cooked=one(transform(flight),guard_text,guard_source())
    cooked=one(cooked,'            expires = None\n','            expires = None\n            previous = b""\n')
    cooked=one(cooked,'                    snapshot=log.read_bytes()', '''                    snapshot=log.read_bytes()
                    if not snapshot.startswith(previous):
                        raise RuntimeError('Ledger truncated or replaced')
                    previous=snapshot''')
    # Do not let an absent --arm field or another mode bypass the gate for V3.
    entry="    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')"
    cooked=one(cooked,entry,entry+'''
    if getattr(opts,'v3_proof',False) and (not ledger or opts.mode!='nora-stages' or opts.arm!='VO'):
        raise ValueError('V3 needs fixed VO')
    ledger_variant(opts)'''+('' if c03 is None else f'\n    if ledger: opts.v3_c03_revision={c03}'))
    anchors=['seal,expires=ledger_receipt(snapshot','if seal is not None:\n                        break',
             "device', 'copy', 'from", 'again,_=ledger_receipt(tail','ledger_files(output/',
             'proc.wait(timeout=15)','final=log.read_bytes()','ledger_receipt(final,']
    if any(cooked.count(a)!=1 for a in anchors) or [cooked.index(a) for a in anchors]!=sorted(cooked.index(a) for a in anchors):
        raise ValueError('collector ordering drift')
    compile(cooked,'offline-flight-text','exec')
    return cooked
