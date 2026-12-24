from pathlib import Path
import os,runpy
m=runpy.run_path(str(Path(os.environ['H'])/'ops/archive-clean.py'))
h,y=map(lambda n:Path(os.environ[n]),('H','Y'))
roots=[h/'conditions']+[y/'ship'/k for k in ('dye','dye2','dye3','allMirror192','full192')]+[h/'msl'/('motion'+str(i)) for i in range(1,5)]
m['clone'](roots,'completed-offscreen')
