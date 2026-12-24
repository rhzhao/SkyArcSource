"""Synthetic receipts only. Does not discover, import or read support jobs."""
import json
from assemble import ROOT, LIBS, DIR, B221, PARENT, sha, rows, save
import compat
import patch
import sys


def declined(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return 1
    raise AssertionError('accepted incorrect provenance')


def sample(slot, parent, inputs, outputs):
    kind, variable = compat.SLOTS[slot]
    return dict(slot=slot,kind=kind,variable=variable,parent=parent,
                parent_manifest_sha256=PARENT,reference_package_sha256=B221,
                inputs=compat.pins(inputs),outputs=compat.pins(outputs),
                state='sealed',default='A',
                submission_sha256=sha('synthetic source '+slot),
                evidence_sha256=sha('synthetic evidence '+slot))


def main(emit):
    locks = rows(ROOT/'selection.csv')
    arms = {key: {lib:(ROOT/folder/(lib+'.metal')).read_text() for lib in LIBS}
            for key,folder in DIR.items()}
    a = arms['A']
    assert compat.choose(a) == ('A', a, True, 'off')
    bad = 0
    for key, bundle in arms.items():
        expected = {r['library']:r['sha256'] for r in locks if r['key']==key}
        assert compat.choose(a,[key],expected)[:3] == (key,bundle,True)
        assert compat.readback(a,[key],expected,key,expected)[0]
        for req,changed in [([key,key],expected), (['?'],expected), ([key,'A'],expected),
                            (key,expected), ([key],{**expected,'night':'bad'}), ([key],{})]:
            assert compat.choose(a,req,changed)[:3] == ('A',a,False)
            bad += 1
        assert not compat.readback(a,[key],expected,key,{**expected,'hardware':'bad'})[0]
        assert not compat.readback(a,[key],expected,'FS' if key=='A' else 'A',expected)[0]
        bad += 2
    bad += declined(compat.choose,{**a,'night':a['hardware']})
    bad += declined(compat.choose,{**a,'apple':''})
    for parent in ('A','FS','F'):
        for slot,(kind,_) in compat.SLOTS.items():
            before = arms[parent]
            # A pre-existing local contrast is only a test payload, never an assistant submission.
            after = arms['GR'] if kind=='source' else before
            r = sample(slot,parent,before,after)
            reply = compat.receive(slot,parent,before,after,r)
            assert reply['merge'] is False and reply['state']=='pending_review'
            other = 'F' if parent!='F' else 'A'
            drift = {**before,'night':arms[other]['night']}
            bad += declined(compat.receive,slot,parent,drift,after,sample(slot,parent,drift,after))
            wrong = before if kind=='source' else arms['GR']
            bad += declined(compat.receive,slot,parent,before,wrong,sample(slot,parent,before,wrong))
            for change in (dict(state='editing'),dict(slot='?'),dict(parent_manifest_sha256='bad'),
                           dict(default='F'),dict(kind='?'),dict(outputs={}),dict(submission_sha256=''),
                           dict(evidence_sha256='0'*64),dict(reference_package_sha256='other')):
                bad += declined(compat.receive,slot,parent,before,after,{**r,**change})
            if kind=='source':
                for name, text in [('clear_dusk',after['clear_dusk']+'\n[[buffer(99)]]'),
                                   ('night',after['night'].replace('bool at_night(', 'bool other_night('))]:
                    changed = {**after,name:text}
                    bad += declined(compat.receive,slot,parent,before,changed,sample(slot,parent,before,changed))
    example = sample('V1','FS',arms['FS'],arms['GR'])
    example['state'] = 'synthetic_example_only'
    example['submission_sha256'] = example['evidence_sha256'] = '0'*64
    bad += declined(compat.receive,'V1','FS',arms['FS'],arms['GR'],example)
    save('receipt.example.json',json.dumps(example,indent=2)+'\n',emit)
    print('Source selections',len(patch.KEYS),'synthetic pending receipts',len(compat.SLOTS)*3,
          'invalid inputs detected',bad,'real receipts 0, no merge')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    main('--emit' in sys.argv)

