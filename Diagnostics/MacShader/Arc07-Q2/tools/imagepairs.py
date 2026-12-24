"""Within a single same-version block, compare all non-diagnostic candidates
to the replay envelope, and cross-check identical signed change masks."""
from audit import *
def analyze(n):
 pix=rows(A/(n+'-pixels.csv'))
 allhits=collections.defaultdict(list)
 for p in pix:
  if p['layer']=='final' and int(p['pixels'])>0 and p['delta_sha']!='-':
   allhits[p['serial'],p['delta_sha'],p['pixels'],p['peak']].append(p['tag'])
 claims=[]
 for (pose,h,c,peak),tags in allhits.items():
  tags=sorted(set(tags))
  if len(tags)<2:continue
  claims.append(dict(pose=pose,digest=h,pixels=c,peak=peak,tags=' '.join(tags)))
 outcsv(A/(n+'-samechanges.csv'),claims)
 print(n,'same signed differences',len(claims))
 if claims:
  for t in collections.Counter(q['tags'] for q in claims).most_common(5):print(t)
if __name__=='__main__':
 for n in sys.argv[1:]:analyze(n)
