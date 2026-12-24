"""How deep does the back of a wall strip sit in its wall? sit.py page   (positive = inside the wall, metres)"""
import sys,collections
page=sys.argv[1];sys.argv=['side.py',page,'0.25'];src=open('side.py').read().split("print('page'")[0].replace("side[k]=b","side[k]=b;sit.append((a if b>0 else 1-a)*w)")
sit=[];exec(src);c=collections.Counter(round(x,2) for x in sit);print('page',page,'strips',len(sit),'back lies inside the wall by (m: count)',c.most_common(9))
