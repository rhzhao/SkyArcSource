"""Reassemble from A1 in memory, check exact unified hunks without a working tree."""
from pathlib import Path
import re
import sys
import patch
from verify import HERE,check,reject
from pinned import load


def apply_delta(src,delta):
    lines=src.splitlines(True)
    out=[]
    cursor=0
    for line in delta.splitlines(True)[2:]:
        if line.startswith('@@ '):
            m=re.fullmatch(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@\n',line)
            start=int(m[1])-1
            check(cursor<=start,'overlapping hunks')
            out+=lines[cursor:start]
            cursor=start
            check(len(out)+1==int(m[2]),'output offset')
        else:
            check(line[0] in ' +-','invalid edit')
            if line[0]!='+':
                check(lines[cursor]==line[1:],'context drift')
                cursor+=1
            if line[0]!='-':
                out.append(line[1:])
    return ''.join(out+lines[cursor:])


def exact_reject(call,reason):
    try:
        call()
    except ValueError as error:
        check(str(error)==reason,'wrong rejection: '+str(error))
        return
    raise AssertionError('accepted: '+reason)


def retired_checks(base):
    expected={'material':patch.transform,'height':patch.transform_height,'prefetch':patch.transform_prefetch}
    check(patch.ARMS==expected,'unexpected public registry')
    for key in ('light','winner','interleave','defer_air','stream','neighbour','zero_lake','zero_spray','contact'):
        exact_reject(lambda:patch.apply(base,arm=key),'F5 unknown arm')
    try:
        patch.ARMS['stream']=patch.transform
        for control in (lambda:check(patch.ARMS==expected,'registry'),
                        lambda:exact_reject(lambda:patch.apply(base,arm='stream',batch_dir=base.parent.parent),'F5 unknown arm')):
            try:
                control()
            except AssertionError as e:
                check(str(e) in ('registry','wrong rejection: F5 requires clone under batch/work'),'mutation reason')
            else:
                raise AssertionError('mutant survived')
    finally:
        del patch.ARMS['stream']
    print('9 keys: exact unknown arm. Simulated stream admission detected by registry and directory-reason mismatch.')


def comment_checks(src):
    before='        float _e442 = bed(p_72.xz, height_tex);'
    for changed in (before+' /* note\n continued */', '        /* note\n end */'+before,
                    before+' // continued '+chr(92)+'\n still a comment',
                    before+' /* note */ '+chr(92)+'\n'):
        x=patch._replace(src,before,changed)
        reason=('F5 dependency profile or M3 mismatch' if '/* note */' in changed
                else 'F5 unsafe height line boundary')
        exact_reject(lambda:patch.transform_prefetch(x),reason)
    for suffix in [' // height note',' /* ok */']:
        x=patch._replace(src,before,before+suffix)
        y=patch.transform_prefetch(x)
        check('f5_bed(p_72.xz, height_tex);'+suffix in y,'lost comment')
        check(patch._mask(y).count('packet(')==patch._mask(x).count('packet('),'lost packet')
        check(y.count('\n')==patch.transform_prefetch(src).count('\n'),'line count')
    print('Four unsafe lexical boundaries rejected. Two single-line cases preserve comment and active packet.')


def check_sources(base,tool):
    a=patch.frozen(base)
    m3=load('M3',tool)
    exact_reject(lambda:patch.apply(base,batch_dir=base.parent.parent),'F5 requires clone under batch/work')
    retired_checks(base)
    comment_checks(a['hardware'])
    for tag,t in patch.ARMS.items():
        for mode in ('off','split','on'):
            reject(t,a['hardware'].replace('// language: metal2.4\n','// language: metal2.4\n// duo219 F1 on\n',1),mode)
            for lib in patch.LIBS:
                src=a[lib]
                out=t(src,mode)
                if mode=='off':
                    check(out==src,tag+' off')
                    continue
                file=HERE/'evidence'/(tag+'-'+mode)/(lib+'.metal')
                check(out.encode()==file.read_bytes(),'source drift')
                check(out.count('// duo219 ')==1 and 'f5_lake_light' not in out,'stacked or retired')
                if tag=='height' and mode=='split':
                    other=HERE/'evidence'/'prefetch-split'/file.name
                    check(out.replace('R7 height split','R7 prefetch split')==other.read_text(),'split differs')
                if mode=='on' and lib=='hardware':
                    delta=(HERE/'evidence'/(tag+'.patch')).read_text()
                    check(apply_delta(src,delta)==out,'bad patch '+tag)
        print(tag,'five off, ten full, hardware unified patch and F1 rejection pass',flush=True)
    print('Clean A1 only. No work clone used. Baseline path and retired arms rejected.')
    import json
    expected=json.loads((HERE/'anchors.json').read_text())
    for lib in patch.LIBS:
        src=a[lib]; block=m3.inject(src)
        check(expected['profiles'][lib]==dict(dependencies=patch._anchors(src,patch._mask(src)),
                 m3=patch._m3(block,patch._mask(block))),'profile mismatch')
    print('Five frozen dependency profiles and pinned M3 cold blocks match.')


if __name__=='__main__':
    check_sources(Path(sys.argv[1]),sys.argv[2])
