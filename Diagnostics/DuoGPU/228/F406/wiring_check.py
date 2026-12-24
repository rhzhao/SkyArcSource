from collect import *
n=int(sys.argv[1])
cert=prov.snap(n)
a=load(cert/'audit.json')
doc=(prov.snap(228)/'wiring.diff').read_text()
treatments=list(prov.spec(n)['arms'])
require(len(treatments)==2 and n in (229,230),'pair')
doc=doc.replace('0.10.35',prov.version(n)).replace('228',str(n))
doc=re.sub(r'\b(FB|FR)\b',lambda m:dict(FB=treatments[0],FR=treatments[1])[m[1]],doc)
require(doc==(cert/'wiring.diff').read_text(),'change beyond name, library or build')
require(a['logs']==prov.controls(n,prov.spec(n)),'manifest')
require(sha(cert/'source.sha256')==a['source'] and sha(cert/'spec.json')==a['spec'],'manifest changed')
for key in ('ios','mac'):
    require(sum(v['found'] for v in a[key]['libs'].values())==(22 if key=='ios' else 20),'product check')
print('same host patch after arm names and numbering',n,treatments)
if n==229:
    for lib in ('daylight','clear_dusk'):
        for arm,sub in [('FT','R3'),('FH','A1')]:
            p=P/'jobs/A1/reply'/sub/(lib+'.metal')
            require(sha(p)==prov.spec(n)['libs'][lib][arm],'author output')
            if arm=='FT':require(sha(p)==sha(Path(os.environ['O'])/'R3'/(lib+'.metal')),'stock FT')
    print('matched shader text for FT/227 R3 and FH/A1')
