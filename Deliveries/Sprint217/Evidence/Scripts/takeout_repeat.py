"""Complete a fourth AA/BB block for removal flights. Independent process order reversed."""
from stock_flights import regular,step,J
from pathlib import Path
import time
for i in (3,4):
 if time.time()>=1797725340:break
 regular('BXvsXB',i,'23,24,09,10',0,mark='remove')
 step(J/'analyze.py','--tag','removed'+str(i),*sorted((J/'runs').glob('*-remove*-time')))
