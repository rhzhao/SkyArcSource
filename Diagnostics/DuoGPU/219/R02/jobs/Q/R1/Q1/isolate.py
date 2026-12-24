from detail import *
boxes={
 1:[('arch_opening',2507,917,2553,943),('bank_bridge_pier',2555,900,2610,960),('castle_roof',2570,1170,2667,1260)],
 2:[('city_gate',590,1140,695,1240),('city_gate_open',630,1178,688,1235),('ridge',587,1664,688,1734),('bridge_deck',2533,1118,2628,1228)],
 3:[('roof_edge',1782,530,1890,544),('right_tower_edge',2480,500,2495,730),('right_tower_cap',2520,429,2630,482)],
 4:[('tower_roof_left',477,566,761,586),('tower_roof_right',2420,630,2800,665),('tower_edge_right',2800,670,2825,900),('gantry',1440,1740,1600,1840)],
 5:[('skyline',2250,0,2853,400)]}
def run():
 with (out/'isolated.csv').open('w') as ff,(out/'landmarks.csv').open('w') as rf:
  c=csv.writer(ff);r=csv.writer(rf)
  c.writerow('set file single_letter other_five_equal_pixels_with_single_different peak nGE8 nGE16 nGE32 other_five_union other_five_peak'.split())
  r.writerow('set file region x0 y0 x1_excl y1_excl pixels maxDelta nGE8 peak_x peak_y'.split())
  for (g,f),d in groups.items():
   if not g.startswith('Nora'):continue
   n=int(f[-5]);ar={a:np.asarray(get(g,f,a).convert('RGB')) for a in d}
   di=spread(list(ar.values()))
   for tag,x0,y0,x1,y1 in boxes[n]:
    roi=di[y0:y1,x0:x1]
    iy,ix=np.unravel_index(roi.argmax(),roi.shape)
    r.writerow([g,f,tag,x0,y0,x1,y1,np.count_nonzero(roi),roi.max(),np.count_nonzero(roi>=8),x0+ix if roi.max() else '',y0+iy if roi.max() else ''])
   y,x=np.nonzero(di)
   arr={a:v[y,x] for a,v in ar.items()}
   for a in ar:
    vals=[v for k,v in arr.items() if k!=a]
    q=(np.maximum.reduce(vals)-np.minimum.reduce(vals)).max(axis=1)
    iso=di[y,x][q==0]
    c.writerow([g,f,a,len(iso),iso.max(initial=0),*(int((iso>=t).sum()) for t in (8,16,32)),np.count_nonzero(q),q.max()])
if __name__=='__main__':run()
