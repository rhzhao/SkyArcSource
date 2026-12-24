from pathlib import Path
import json,base64,re
D=Path(__file__).resolve().parents[1]; O=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234')
data=json.loads((D/'checks/final-data.json').read_text())
html=(D/'tools/report.html').read_text().replace('__DATA__',json.dumps(data,ensure_ascii=False,separators=(',',':'))).replace('__CODE__',(D/'tools/report.js').read_text())
assert '__DATA__' not in html
# Full local report can be opened directly from the SSD.
(O/'index.html').write_text(html)
# Preview transport cannot resolve a relative folder in the viewer. Use actual unresized PNG bytes.
for p in ['desk','phone','dusk','overlay']:
 numbers={'desk':[5,6],'phone':[5,6],'dusk':[16,15],'overlay':[28,48]}[p]
 items={photo['name']:'data:image/png;base64,'+base64.b64encode((O/'photos'/photo['name']).read_bytes()).decode('ascii') for photo in data['photos'] if int(photo['id']) in numbers}
 init={'desk':'','phone':'','dusk':"period=clockPeriod='dusk';view='handover';","overlay":"period=clockPeriod='dusk';$('mode').value='newold';"}[p]
 f=html.replace("function ref(p){return 'photos/'+p.name}",'const previews='+json.dumps(items)+";function ref(p){return previews[p.name]||'photos/'+p.name}").replace('readState();pick();',init+'readState();pick();')
 (D/'checks'/('web-'+p+'.html')).write_text(f)
