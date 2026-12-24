import sys,collections,xml.etree.ElementTree as ET
s=ET.parse(sys.argv[1]);vals={e.get("id"):e for e in s.iter() if e.get('id')}
def decode(c):
 e=vals[c.get('ref')] if c.get("ref") else c
 return e.text or e.get('fmt')
print([n.text for n in s.findall('.//mnemonic')])
info=collections.defaultdict(list)
for row in s.findall('.//row'):
 data=list(map(decode,row))
 if 'SkyArcApple' in data:
  if len(data)>=14: info[data[7],data[5]].append(data[:4])
  else: info[len(data),str(data[4])].append(data[:7])
for k,v in info.items():print(k,len(v),' | '.join(str(x[:3]) for x in [v[0],v[len(v)//2],v[-1]]))
