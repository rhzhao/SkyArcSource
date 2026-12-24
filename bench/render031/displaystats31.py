"""Composite presentedTime view of a fixed sweep; timestamps are never joined across cuts."""
from data31 import *
from flightcuts import audit
from energy import psamples
import itertools
def single(name):
 path=D/'display'/name
 assert (path/'checked').is_file()
 groups,legs,jumps=audit(path)
 for k,rows in [('groups',groups),('legs',legs),('transitions',jumps)]:
  if rows:save('06-'+name+'-'+k+'.csv',rows)
 for v in groups:
  if (v['part']=='formal' and v['category'] in ('city','shock','other')) or v['part']=='inc-preroll':
   print(name,v['period'],v['category'],v['n'],round(v['fps'],2),v.get('slowest_1s'),round(v['ms_95'],1),round(v['ms_99'],1),round(v['lag_95'],1),round(v.get('mac_w_mean')or 0,2),v['heat'])
if __name__=='__main__':
 for x in sys.argv[1:]:single(x)
