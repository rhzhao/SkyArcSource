"""Window totals from the per-frame and per-draw tables. No new geometry."""
import csv, statistics as st, sys
from collections import defaultdict
def rd(n): return list(csv.DictReader(open(n)))
WIN={'town':(7.37,9.60),'east':(16.30,17.30),'route':(0,1000)}
inw=lambda r,w:WIN[w][0]<=float(r['t'])<WIN[w][1] and r['shot']=='0'
F=rd('frames-all.csv');D=rd('draws-all.csv')
P=defaultdict(list)
for r in rd('pages-all.csv'):P[r['serial']].append(r)
out=[]
def put(w,k,v,base=None): out.append(dict(window=w,metric=k,value=v,pct='' if base in(None,0) else round(100*v/base,4)))
for w in('town','east','route','dome325'):
    f=[r for r in F if (r['serial']=='325' if w=='dome325' else inw(r,w))]
    ids={r['serial']for r in f};d=[r for r in D if r['serial'] in ids]
    s=lambda k:sum(int(r[k])for r in f);T=s('tris');N=s('draws')
    put(w,'frames',len(f));put(w,'draws',N);put(w,'tris',T)
    for k in('off','empty','hidden','open','seen','near'):put(w,'tri_'+k,s(k),T)
    for u in('seg','tile','draw'):
        for k in('off','empty','hidden'):put(w,f'{u}_{k}_count',s(f'{u}_{k}'));put(w,f'{u}_{k}_tris',s(f'{u}_{k}_t'),T)
    put(w,'seg_offbox_tris',s('seg_offbox_t'),T);put(w,'draw_offbox_count',s('draw_offbox'),N);put(w,'draw_offbox_tris',s('draw_offbox_t'),T)
    dead=s('dead_seg_t');put(w,'dead_seg_tris',dead,T)
    for k in('dead_shadow_day_t','dead_shadow_dusk_t','dead_mirror_t','dead_any_t'):put(w,k+'_of_dead',s(k),dead)
    put(w,'mirror_only_unsubmitted_tris',s('mirror_only_t'))
    w0=[r for r in d if r['reason']!='keep'];k0=[r for r in d if r['reason']=='keep']
    put(w,'whole_draw_any_count',len(w0),N);put(w,'whole_draw_any_tris',sum(int(r['tris'])for r in w0),T)
    put(w,'frames_with_whole_draw',len({r['serial']for r in w0}),len(f))
    per=[sum(int(r['tris'])for r in w0 if r['serial']==i)for i in ids]; put(w,'whole_draw_tris_median_per_frame',st.median(per))
    for c,name in(('tilebox_off','W0_tilebox'),('box_off','W0_segbox'),('v_rule','V_rule_whole')):
        x=[r for r in d if r[c]=='1'];t=sum(int(r['tris'])for r in x);put(w,name+'_draws',len(x),N);put(w,name+'_tris',t,T)
        for k in('dep_day','dep_dusk','dep_mirror'):put(w,name+'_'+k,sum(int(r[k])for r in x),t)
        m=defaultdict(int)
        for r in x:m[r['serial']]+=int(r['tris'])
        y=[m[i]for i in ids];put(w,name+'_per_frame_median',st.median(y));put(w,name+'_per_frame_max',max(y));put(w,name+'_frames',sum(v>0 for v in y),len(f))
    put(w,'H231_removed_tris',s('h231_removed_t'),T)
    boxed=[r for r in d if r['box_off']=='1'];per=[sum(int(r['tris'])for r in boxed if r['serial']==i)for i in ids]
    put(w,'box_draw_tris_median_per_frame',st.median(per));put(w,'frames_with_box_draw',sum(x>0 for x in per),len(f))
    put(w,'kept_draw_dead_head_tail_tris',sum(int(r['head_dead'])+int(r['tail_dead'])for r in k0),T)
    whole=sum(1 for i in ids for p in P[i] if int(p['open'])+int(p['seen'])+int(p['near'])==0)
    pt=sum(sum(int(p[k])for k in('off','empty','hidden'))for i in ids for p in P[i] if int(p['open'])+int(p['seen'])+int(p['near'])==0)
    put(w,'whole_page_frames',whole,sum(len(P[i])for i in ids));put(w,'whole_page_tris',pt,T)
    pc=sum(sum(int(p[k])>0 for k in('seen',))for i in ids for p in P[i]);put(w,'page_frames_with_samples',pc)
with open('summary.csv','w')as f:
    q=csv.DictWriter(f,out[0]);q.writeheader();q.writerows(out)
# persistence of a droppable original draw, keyed by exact range
run=defaultdict(list)
for r in D:
    if r['box_off']=='1': run[(r['page'],r['first'],r['end'])].append(int(r['serial']))
L=[]
for k,v in run.items():
    a=v[0];p=a
    for x in v[1:]+[None]:
        if x!=p+1 if x else True: L.append(p-a+1);a=x
        p=x
x=[r for r in D if r['v_rule']=='1'];print('V rule whole draws, all 690:',len(x),3*sum(int(r['tris'])for r in x),'indices (V1 archive 1731 / 169619220)')
print('box draw runs',len(L),'median frames',st.median(L),'single frame',sum(x==1 for x in L))
with open('page_summary.csv','w')as f:
    q=csv.writer(f);keys=('off','empty','hidden','open','seen','near','dead_off_seg','dead_hidden_seg','day_off','day_hidden','dusk_off','dusk_hidden','mirror_off','mirror_hidden')
    q.writerow(('window','page','frames','tris')+keys)
    for w in WIN:
        a=defaultdict(lambda:[0]*15)
        for r in F:
            if inw(r,w):
                for p in P[r['serial']]:
                    x=a[int(p['page'])];x[14]+=1
                    for i,k in enumerate(keys):x[i]+=int(p[k])
        for p,x in sorted(a.items()):q.writerow([w,p,x[14],sum(x[:6])]+x[:14])
w0=lambda n:{k:sum(int(r[k])for r in rd(n) if r['shot']=='0')for k in('off','empty','hidden','open','seen','near','seg_hidden_t','seg_empty_t','draw_hidden_t','draw_empty_t','tris')}
with open('slack.csv','w')as f:
    q=csv.writer(f);h=None
    for n,l in(('s256','1/256'),('town','1/64'),('s16','1/16')):
        x=w0(f'frames-{n}.csv')
        if not h:h=list(x);q.writerow(['slack_px']+h)
        q.writerow([l]+[x[k]for k in h])
for r in out:
    if r['metric'][:2]in('W0','V_','H2'):print(*r.values())
