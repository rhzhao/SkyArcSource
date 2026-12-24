from pathlib import Path
import sys,xml.etree.ElementTree as E
q=Path(__file__).resolve().parents[1]/'analysis/metal'
for s in sys.argv[1:]:
 f=q/(s+'.xml')
 try:
  first=[];n=0; cols=[]
  for _,e in E.iterparse(f):
   if e.tag=='schema':cols=[v.text for v in e.findall('.//mnemonic')]
   elif e.tag=='row':
    n+=1
    if not first:first=[str(v.text or v.get('fmt',''))[:43] if v.tag not in ['process','thread'] else 'target?' for v in e]
    e.clear()
  print(s,n,','.join(cols),'\n','|'.join(first))
 except Exception as ex:print(s,type(ex))
