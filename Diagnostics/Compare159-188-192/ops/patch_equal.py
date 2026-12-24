from pathlib import Path
p=Path(__file__).with_name('capture.py')
s=p.read_text()
def edit(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a))
 s=s.replace(a,b)
edit("    if version==159:", """    if label=='full':
        assert version==159 and q==2
        changes.append(("'--duo', opts.mode, '--run', run]","'--duo', opts.mode, '--run', run, '--match-full']"))
    if version==159:""")
edit("    if mode=='photos':", """    if label=='full':
        assert sizes=={(2853,2007,2853,2007)}
    if version==159 and mode=='photos':
        cold=sorted(x.stem for x in (data/'warmup').glob('*.png'))
        assert cold==[i for i in ids if (int(i)-1)%14==0],cold
    if mode=='photos':""")
p.write_text(s)
