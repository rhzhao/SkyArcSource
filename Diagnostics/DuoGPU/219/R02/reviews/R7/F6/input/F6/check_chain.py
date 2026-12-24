"""Verify A1 night in every independently assembled set."""
import json
from check import HERE, BASE, sha256
import patch

def audit():
    for directory in (BASE/'A1', HERE/'libraries/split', HERE/'libraries/on',
                      HERE/'zero/libraries/split', HERE/'zero/libraries/on',
                      HERE/'lifetime/libraries/split', HERE/'lifetime/libraries/on',
                      HERE/'rough/libraries/split', HERE/'rough/libraries/on', HERE/'profile/libraries'):
        a,b=[(directory/(n+'.metal')).read_text() for n in ('hardware','night')]
        if directory==BASE/'A1':
            reference=[patch.block(lib,'at_night') for lib in (a,b)]
        assert [patch.block(lib,'at_night') for lib in (a,b)]==reference
        assert b==(BASE/'A1/night.metal').read_text()
        print(directory,'night A1 exact; hardware/vehicle time predicates retained')
    assert len(list((HERE/'evidence').glob('*_*.json')))==9
    for file in sorted((HERE/'evidence').glob('*_*.json')):
        data=json.loads(file.read_text())
        assert data['written'] and not data['package'] and data['night_policy']=='a1'
        assert data['out_sha256']==data['cand_sha256']
        assert data['allow_bind']==(['function_constant(0)'] if file.name.startswith('profile') else [])
        print(file.name,'ordinary mode, exact disk output',sha256(file.read_bytes()).hexdigest())

if __name__=='__main__':
    audit()
