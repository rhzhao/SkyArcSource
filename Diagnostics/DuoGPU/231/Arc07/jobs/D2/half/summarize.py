"""Window sums for both rasters. Shots excluded, frame 325 single."""
import csv
from collections import defaultdict
rd=lambda p:list(csv.DictReader(open(p)))
WIN={'town':(7.37,9.60),'dome':(8.60,9.60),'east':(16.30,17.30),'tail':(19.60,20.60),'crest':(17.80,18.80),'route':(0,21)}
G=('glass','wall','special54_60','metal33_35','ground','road24_28','generic0','other')
PX=1536*1081
def cls(k):
    if k<0:return 'hole'
    if k in(32,37,63):return G[0]
    if 38<=k<=45 or k==64:return G[1]
    if 54<=k<=60:return G[2]
    if 33<=k<=35:return G[3]
    if k in(46,48,50,51,52,65,66,67):return G[4]
    if 24<=k<=28:return G[5]
    return G[6] if k==0 else G[7]
out=[];mo=[];po=[]
for run in('all64','all32'):
    F=rd(f'frames-{run}.csv'); T={k:defaultdict(list)for k in('materials','depth','newtris','pages')}
    for k in T:
        for r in rd(f'{k}-{run}.csv'):T[k][r['serial']].append(r)
    for w in list(WIN)+['frame325']:
        f=[r for r in F if(r['serial']=='325'if w=='frame325'else WIN[w][0]<=float(r['t'])<WIN[w][1]and r['shot']=='0')]
        s=lambda k:sum(int(r[k])for r in f); ids=[r['serial']for r in f]; a,b=s('f_px'),s('h_px')
        def put(k,v,base=None,note=''):out.append((run,w,k,v,''if not base else round(100*v/base,3),note))
        put('frames',len(f));put('frames_with_facade_px',sum(int(r['f_px'])>0 for r in f));put('frames_h_loses_all_px',sum(int(r['f_px'])>0==int(r['h_px'])for r in f))
        put('f_px',a,PX*len(f),'of screen');put('h_px',b,PX*len(f),'of screen')
        for k in('same_px','swap_px','hole_px'):put(k,s(k),a,'of F px')
        put('hole_above_horizon',s('hole_above_horizon'),s('hole_px'),'of holes')
        per=sorted(100*(int(r['swap_px'])+int(r['hole_px']))/int(r['f_px'])for r in f if int(r['f_px']))
        per2=sorted(100*int(r['swap_px'])/int(r['f_px'])for r in f if int(r['f_px']))
        if per:put('changed_pct_min_med_max','/'.join(f'{x:.1f}'for x in(per[0],per[len(per)//2],per[-1])));put('swap_pct_min_med_max','/'.join(f'{x:.1f}'for x in(per2[0],per2[len(per2)//2],per2[-1])))
        put('new_px_of_h',s('swap_px'),b,'of H px')
        for k in('f_vis_tris','h_vis_tris'):put(k,s(k))
        put('new_vis_tris',s('new_vis_tris'),s('h_vis_tris'),'of H visible');put('lost_vis_tris',s('lost_vis_tris'),s('f_vis_tris'),'of F visible')
        for x in('hits','order_pass','quad_prims','full_quads','quads'):put('f_'+x,s('f_'+x));put('h_'+x,s('h_'+x),s('f_'+x),'of F')
        if b:put('hits_per_px_f_h',f"{s('f_hits')/a:.2f}/{s('h_hits')/b:.2f}");put('prims_per_active_quad_f_h',f"{s('f_quad_prims')/s('f_quads'):.3f}/{s('h_quad_prims')/s('h_quads'):.3f}")
        h=defaultdict(int)
        for i in ids:
            for r in T['depth'][i]:h[int(r['bin16'])]+=int(r['px'])
        n=sum(h.values())
        if n:
            assert n==s('swap_px')
            for q in(.1,.25,.5,.75,.9,.95):
                c=0
                for k in sorted(h):
                    c+=h[k]
                    if c>=q*n:put(f'depth_p{int(q*100)}_m',round(2**((k+.5)/16),4)if k>-999 else '<0.001');break
            for lo in(1,10,100):put(f'depth_ge_{lo}m_px',sum(v for k,v in h.items()if k>-999 and 2**(k/16)>=lo),n,'of swap')
        m=defaultdict(int)
        for i in ids:
            for r in T['materials'][i]:m[int(r['f_material']),int(r['h_material']),int(r['same_surface'])]+=int(r['px'])
        put('swap_same_material',sum(v for(x,y,z),v in m.items()if not z and x==y),s('swap_px'),'of swap')
        gm=defaultdict(int)
        for(x,y,z),v in m.items():
            mo.append((run,w,x,y,z,v))
            if not z:gm[cls(x),cls(y)]+=v
        gf,gh,gn=[defaultdict(int)for _ in range(3)]
        for(x,y,z),v in m.items():
            gf[cls(x)]+=v;gh[cls(y)]+=v
            if not z:gn[cls(y)]+=v
        assert sum(gf.values())==a and sum(v for k,v in gh.items()if k!='hole')==b and gn['glass']==s('new_glass') and gn['wall']==s('new_wall')
        for g in G:put('f_'+g,gf[g],a,'of F px');put('h_'+g,gh[g],b,'of H px');put('new_'+g,gn[g],gh[g],'of H px in group')
        for g in(46,40,32,37,33,0):
            put(f'f_mat{g}',sum(v for(x,y,z),v in m.items()if x==g),a,'of F px');put(f'h_mat{g}',sum(v for(x,y,z),v in m.items()if y==g),b,'of H px')
        for(x,y),v in sorted(gm.items()):put(f'flow_{x}->{y}',v,a,'of F px')
        nt=defaultdict(int)
        for i in ids:
            for r in T['newtris'][i]:nt[cls(int(r['material']))]+=int(r['tris'])
        for k,v in nt.items():put('newtris_'+k,v,s('new_vis_tris'),'of new tris')
        pg=defaultdict(lambda:[0]*5)
        for i in ids:
            for r in T['pages'][i]:
                for j,k in enumerate(('f_px','f_px_removed','became_hole','h_new_px','h_px')):pg[int(r['page'])][j]+=int(r[k])
        for k,v in sorted(pg.items()):po.append((run,w,k,*v))
        for k in('mirror_tiles','mirror_tris'):put(k,s(k));put(k+'_masked_in_main',s(k+'_masked_in_main'),s(k),'of mirror list')
        put('near_skipped',s('near_skipped'))
for n,h,r in(('summary',('raster','window','metric','value','pct','base'),out),('material_matrix',('raster','window','f_material','h_material','same_surface','px'),mo),('page_windows',('raster','window','page','f_px','f_px_removed','became_hole','h_new_px','h_px'),po)):
    q=csv.writer(open(n+'.csv','w'));q.writerow(h);q.writerows(r)
D={(a,b,c):(v,p)for a,b,c,v,p,_ in out}
x=[(abs(D['all64',w,m][0]-D['all32',w,m][0])/max(1,D['all64',w,m][0]),w,m)for(a,w,m)in D if a=='all64'and m in('f_px','h_px','swap_px','hole_px','h_glass','new_glass','new_wall','h_wall')]
print('largest relative gap between rasters on key counts',max(x))
