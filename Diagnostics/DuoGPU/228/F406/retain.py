"""Offline inventory of a rejected *whole* stills take. No device interaction, overwrites or filtering."""
from common import *
P=Path(__file__).resolve().parent
from collections import Counter
def package(label):
    require(re.fullmatch(r'r[456]-(day|dusk)-(A|F|FT|FH|FW|FC)',label) is not None,'fixed range')
    r=int(label[1])
    source=P/'runs'/label
    require(source.is_dir() and not source.is_symlink() and not (P/f'R{r}/screen.json').exists(),'frozen')
    root=source/'data'
    spec=load(source/'spec.json')
    require(spec['kind']=='nora-photos' and spec['build']==224+r,'not a valid photo run')
    frames=rows(root/'flight.csv')
    heat=Counter(int(x['thermal'])for x in frames)
    meter=load(root/'nora219.json')
    states=sorted(set(heat)|{int(meter['end_thermal'])})
    require(len(frames)==690 and len(list(root.glob('*.png')))==5 and max(states)<3 and (len(states)>1 or max(states)==2),'stable attempt cannot be removed')
    require((source/'after.json').is_file() and spec['label']==meter['run'] and spec['arm']==meter['lab']['actual'],'package')
    earlier=P/f'R{r}/rejected'
    earlier.mkdir(exist_ok=True)
    target=earlier/(label+'-thermal'+''.join(str(n) for n in states)+'-'+stamp())
    results=[i for i in (P/'results').glob('*.json') if label in i.stem.split('_')]
    verified=[f for f in results if label in (load(f).get('a'),load(f).get('b'))]
    require(len(results)==len(verified) and not target.exists(),'unexpected data')
    record=dict(label=label,at=now(),run=spec['label'],to=target.name,heat_counts=heat,end=meter['end_thermal'],files=tree(source),evidence={f.name:sha(f)for f in results},reason='Whole flight excluded due to within-run thermal state transition or thermal >=2. Keep all evidence.')
    put(target.with_suffix('.receipt.json'),record)
    source.rename(target)
    if results:
        path=target/'comparisons';path.mkdir()
        for file in results:file.rename(path/file.name)
    require(all(sha(target/path)==h for path,h in record['files'].items()),'retention')
    require(all(sha(target/'comparisons'/path)==h for path,h in record['evidence'].items()),'pair retention')
    print(record['label'],target.name,heat,record['end'],len(verified))
if __name__=='__main__':
    with (SCOPE/'exclusive.lock').open('r')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for name in sys.argv[1:]:package(name)
