import pathlib as p
src=open('reports/apple163/poses.txt').readlines()
for n,x in enumerate(('day','dusk','sunset','night')):
 d=p.Path('/tmp/sky163/dev')/x;d.mkdir(parents=True, exist_ok=True)
 (d/'views.txt').write_text(''.join(f'{i+1+8*n:02d}'+t[2:] for i,t in enumerate(src)))
