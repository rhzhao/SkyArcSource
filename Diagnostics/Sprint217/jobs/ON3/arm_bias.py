"""ON3: read-only. Right-arm (swapped) bias from FX07 evidence03 A/A and B/B q2 rows."""
import csv,sys
p=sys.argv[1] if len(sys.argv)>1 else '../FX07/evidence03/timing.csv'
for r in csv.DictReader(open(p)):
    if r['quality']=='2' and r['job'] in('AA-time-2-clean','BBXvsXBB-time-2-clean'):
        print(r['job'][:4],r['id'],'ABBA',r['gain_ABBA'][:7],'BAAB',r['gain_BAAB'][:7])
