"""Cross-check the launch budget assuming no failures. No app or device access."""
from itertools import product
import csv,sys
w=csv.writer(sys.stdout,lineterminator='\n')
w.writerow(('schedule','recording','diag','n_record_sets','capture_runs','noise','alternating','total','headroom','cold_min','fits_count_and_continuity_only'))
for (schedule,sets,runs),(fmt,n,ok) in product(
    [('one',3,4),('remove',4,4),('remove_with_p1_repeat',5,4),('explore',4,6),('explore_with_p1_repeat',5,6)],
    [('two60',1,True),('one60',2,True),('legacy32_lower_bound',4,False)]):
    total=6+sets*n+4+runs
    w.writerow([schedule,fmt,6,sets,sets*n,4,runs,total,20-total,3*total,ok and total<=20])
assert 2*60 + 5 - len({150,264,429,504,549}.intersection(set(range(228,288))|set(range(459,519))))==123
assert 2853*2007==5725971

