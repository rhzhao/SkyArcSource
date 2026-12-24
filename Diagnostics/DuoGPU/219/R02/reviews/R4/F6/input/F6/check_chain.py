"""Resolve every M1 night warning directly against the exact two A1 signatures."""
import json
from check import HERE, BASE, sha256
import patch

def audit():
    for directory in (BASE/'A1', HERE/'libraries/split', HERE/'libraries/on',
                      HERE/'zero/libraries/split', HERE/'zero/libraries/on',
                      HERE/'lifetime/libraries/split', HERE/'lifetime/libraries/on',
                      HERE/'profile/libraries'):
        a,b=[(directory/(n+'.metal')).read_text() for n in ('hardware','night')]
        if directory==BASE/'A1':
            reference=[patch.block(lib,'at_night') for lib in (a,b)]
        assert [patch.block(lib,'at_night') for lib in (a,b)]==reference
        entries=patch.ENTRIES+('brdf',)
        if 'f6_air_fs(' in a:
            entries+=tuple('f6_'+e for e in patch.ENTRIES)
        for entry in entries:
            x,y=patch.block(a,entry),patch.block(b,entry)
            assert 'at_night()' not in x and 'at_night(g)' not in y
            assert x.replace('at_night(g)','at_night()')==y,entry
        print(directory,len(entries),'exact except A1 at_night argument, original predicates retained')
    for file in sorted((HERE/'evidence').glob('*_*.json')):
        data=json.loads(file.read_text())
        assert data['written'] and not data['package']
        assert data['out_sha256']==data['cand_sha256']
        assert data['allow_bind']==(['function_constant(0)'] if file.name.startswith('profile') else [])
        print(file.name,'ordinary mode, exact disk output',sha256(file.read_bytes()).hexdigest())

if __name__=='__main__':
    audit()
