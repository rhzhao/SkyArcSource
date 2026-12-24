"""Read-only audit by default. --fresh NAME creates only jobs/D1/r2/NAME.
Generate only CPU projections, inspect existing archived captures, no project build."""
from replay import *
def cmd(file,*args):
    return [sys.executable,'-B',str(K/file),*map(str,args)]
def compare(path):
    expected=K/'data'
    names=lambda p:{f.name for f in p.iterdir() if f.is_file() and f.suffix}
    assert names(expected)==names(path)
    data=sorted(names(expected))
    for name in data:
        assert sha(expected/name)==sha(path/name),name
    print('PASS independent CPU replay, matching',len(data),'non-executable artifacts.',flush=True)
def main():
    assert Path.cwd().resolve()==K
    if len(sys.argv)==3 and sys.argv[1]=='--fresh':
        tag=sys.argv[2]
        assert re.fullmatch('[A-Za-z][a-zA-Z0-9_-]*',tag)
        out=K/tag
        assert not out.exists()
        subprocess.run(cmd('replay.py',tag),check=True)
        for f in ('coverage.py','make_cases.py','register.py','ff.py','faces.py','audit.py'):
            subprocess.run(cmd(f),cwd=out,check=True)
        subprocess.run(cmd('micro.py','cases.json'),cwd=out,check=True)
        compare(out)
    elif len(sys.argv)==1:
        assert sha(K/'data/inputs.sha256')==hashlib.sha256(verify().encode()).hexdigest()
        subprocess.run(cmd('micro.py','data/cases.json'),check=True)
        os.chdir(K/'data')
        import audit
        assert audit.validate()==json.loads(Path('receipt.json').read_text())
        print('PASS read-only input, receipt and six standalone CPU counterexample checks.')
    else:raise SystemExit('python3 -B reproduce.py [--fresh NEW_NAME]')
if __name__=='__main__':main()
