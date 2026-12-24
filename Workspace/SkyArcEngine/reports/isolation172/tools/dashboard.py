"""Create a local evidence viewer. Raw readbacks are linked by their immutable names."""
import json
from analyze import base,read,cams
from matrix import labels,codes
def dump():
    def data(name):return read(base/(name+'.csv')) if (base/(name+'.csv')).exists() else []
    records=dict(cams=cams,labels=labels,codes=codes,stages=data('stages-pairs'),
                 timing=data('timing-pairs'),images=data('images'),motion=data('motion'),
                 runs=data('checks/runs'),flights=data('flight172'),overlap=data('checks/reflection-overlap'))
    if (base/'restored.csv').exists():
        info={r['id']:r for r in read(base/'raw/174-backall/flight.csv')}
        records['restored']=[dict(**r,scene=info[r['id']]['scene'],alt=round(float(info[r['id']]['y'])),period=info[r['id']]['period']) for r in data('restored')]
    else:records['restored']=[]
    html=(base/'tools/view.html').read_text()
    (base/'index.html').write_text(html.replace('/*DATA*/',json.dumps(records,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')))
if __name__=='__main__':dump()
