import base64,os,sys
from pathlib import Path
root=Path(os.environ['OUT'])/'originals'
for pair in sys.argv[1:]:
    photo=pair.split('-')[0]; slots=pair.split('-')[1:]
    out=Path('tmp')/f'proof-{pair}.html'
    if out.exists():continue
    with out.open('x') as f:
        f.write('<!doctype html><html><head><meta charset="UTF-8"><style>body{margin:0;display:grid;grid-template-columns:repeat('+str(len(slots))+',1fr);gap:8px;font:14px sans-serif}div{min-width:0}img{display:block;width:100%;aspect-ratio:2853/2007}</style></head><body>')
        for slot in slots:
            p=root/(photo+'-'+slot+'.png')
            f.write('<div>'+photo+' '+slot+'<img src="data:image/png;base64,'+base64.b64encode(p.read_bytes()).decode('ascii')+'"></div>')
        f.write('</body></html>')
