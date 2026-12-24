from collect import P,load,rows
from pathlib import Path
import json
dest=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU227')
def make():
    fixed=rows(P/'results/fixed.csv')
    summary=load(P/'results/summary.json')
    info=dict(fixed=fixed,**summary)
    raw=(P/'comparison.template').read_text().replace('DATA_HERE',json.dumps(info,ensure_ascii=False,allow_nan=False))
    (dest/'Arc07.html').write_text(raw)
if __name__=='__main__':make()
