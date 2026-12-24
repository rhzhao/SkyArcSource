"""One final counterbalanced pair. Retain all original runs, including failed drift checks."""
from stock_flights import J, D, regular, step
import time
cut=1797726420 # Do not start another block after 16:27 PST.
for pair in ('BXvsXMixS11','BXvsXB'):
    if time.time()>=cut or (D/'halt').exists():break
    regular(pair,3,'27,21,23,28',int(pair=='BXvsXMixS11'),mark='fogfly')
step(J/'analyze.py','--tag','fogflight_final',*sorted(p for p in (J/'runs').glob('*-fogfly*-time') if (p/'ok').is_file()))
