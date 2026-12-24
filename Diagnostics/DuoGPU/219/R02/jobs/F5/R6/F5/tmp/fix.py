from pathlib import Path as P
p=P('patch.py')
s=p.read_text().replace('F5 R5','F5 R6')
s=s.replace("        if _mask(body)[decl.end():end].strip():",r"""        # Never cut a block comment, continued line or literal in half.
        # A comment can start on the previous line and close before float.
        if (any(t.start()<edge<t.end() for t in _TRIVIA.finditer(body)
                for edge in (decl.start(),end)) or
            re.search(r'\\[ \t]*\r?\n',body[:end+1])):
            raise ValueError('F5 unsafe height line boundary')
        if _mask(body)[decl.end():end].strip():""")
p.write_text(s)
p=P('inheritance.py');s=p.read_text().replace('reviews/R4','reviews/R5').replace('Frozen R4','Frozen R5').replace('238a9eb179b77678db3e43a3cbe05f7fb9d6fce85b0c5c16ad012cb7d47e4f7c','aba53352d5e2e184e42367e0600cba6d75f4a4e67ad4be86d3a4db95459c0955')
i=s.index("                expected=patch._replace(old,");j=s.index('                check(expected==new',i)
s=s[:i]+"""                expected=patch._replace(old,'// duo219 F5 R5 ','// duo219 F5 R6 ')
"""+s[j:]
p.write_text(s.replace(' and prefetch-on empty-line removal',''))
p=P('assembly_check.py');s=p.read_text().replace('R5 height','R6 height').replace('R5 prefetch','R6 prefetch')
i=s.index('def check_sources')
s=s[:i]+'''def exact_reject(call,reason):
    try:
        call()
    except ValueError as error:
        check(str(error)==reason,'wrong rejection: '+str(error))
        return
    raise AssertionError('accepted: '+reason)


def retired_checks(base):
    expected={'material':patch.transform,'height':patch.transform_height,'prefetch':patch.transform_prefetch}
    check(patch.ARMS==expected,'unexpected public registry')
    for key in ('light','winner','interleave','defer_air','stream','neighbour','zero_lake','zero_spray'):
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
    print('8 keys: exact unknown arm. Simulated stream admission detected by registry and directory-reason mismatch.')


def comment_checks(src):
    before='        float _e442 = bed(p_72.xz, height_tex);'
    for changed in (before+' /* note\\n continued */', '        /* note\\n end */'+before,
                    before+' // continued '+chr(92)+'\\n still a comment',
                    before+' /* note */ '+chr(92)+'\\n'):
        x=patch._replace(src,before,changed)
        exact_reject(lambda:patch.transform_prefetch(x),'F5 unsafe height line boundary')
    for suffix in [' // height note',' /* ok */']:
        x=patch._replace(src,before,before+suffix)
        y=patch.transform_prefetch(x)
        check('f5_bed(p_72.xz, height_tex);'+suffix in y,'lost comment')
        check(patch._mask(y).count('packet(')==patch._mask(x).count('packet('),'lost packet')
        check(y.count('\\n')==patch.transform_prefetch(src).count('\\n'),'line count')
    print('Four unsafe lexical boundaries rejected. Two single-line cases preserve comment and active packet.')


'''+s[i:]
i=s.index('    reject(lambda:patch.apply(base');j=s.index('    for tag,t in patch.ARMS',i)
s=s[:i]+"""    exact_reject(lambda:patch.apply(base,batch_dir=base.parent.parent),'F5 requires clone under batch/work')
    retired_checks(base)
    comment_checks(a['hardware'])
"""+s[j:]
p.write_text(s)
