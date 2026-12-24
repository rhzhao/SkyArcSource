"""Within-process six pairs per station, plus same-index N62:N64 only."""
from model import *
def load():
    data=defaultdict(dict)
    sites=defaultdict(set)
    union=defaultdict(set)
    for v in rows(R/'samples.csv'):
        s=int(v['serial'])
        k=int(v['x'])+W*int(v['y'])
        j=FRAMES.index((v['group'],int(v['rep'])))
        frame=data[s,j]
        assert k not in frame and 0<=k<P
        frame[k]=tuple(int(v[n],16) for n in NAMES+['bgra','depth'])
        if int(v['site']):sites[s].add(k)
        if int(v['union']):union[s].add(k)
    assert all(len(data[s,j])==len(data[s,0]) for s in SER for j in range(8))
    return data,sites,union
def unit(i,j):
    g,r=FRAMES[i]
    h,q=FRAMES[j]
    assert (g==h and r<q) or (g!=h and r==q)
    return g if g==h else 'cross'
def metrics(v):
    d=[x for x in v if x['branch']]
    def vals(k):return [x[k] for x in v if x[k] is not None]
    def freq(k):return sum(vals(k))
    def peak(k):return max(vals(k),default=None)
    def avg(k):
        q=vals(k)
        return sum(q)/len(q) if q else None
    z=dict(rows=len(v),branch=len(d),same_flip=freq('estimates_agree_flip'),visible_path=len(vals('vis_both_exact')),
           same_visible=freq('vis_both_exact'),read_forward=freq('faceforward_read'),est_word_agree=freq('estimates_agree_words'),
           same_fp=freq('estimates_agree_fp'),post_flip=freq('normal_flip_later'),visible_n_peak_deg=peak('vis_n_deg'),
           visible_fp_peak_abs=peak('vis_fp_abs'),glass_visible_peak_deg=peak('glass_model_deg_vis'),glass_cpu_peak_deg=peak('glass_model_deg_f'))
    for m in ('f','h'):
        for k in ('n_exact','n_equal_components','fp_exact'):
            z[m+'_'+k]=freq(m+'_'+k)
        for k in ('n_max_abs','n_max_ulp','n_deg','fp_abs','fp_ulp'):
            z[m+'_peak_'+k]=peak(m+'_'+k)
            z[m+'_mean_'+k]=avg(m+'_'+k)
        z[m+'_fp_within1']=sum(x<=1 for x in vals(m+'_fp_ulp'))
        z[m+'_n_within1']=sum(x<=1 for x in vals(m+'_n_max_ulp'))
    return z
def stats_from_site(list_d):
    return {k:int(any(v[k] for v in list_d)) for k in NS+['word_'+n for n in NAMES]}
def textjoin(v):return ' '.join(map(str,v))
def hexv(q):return tuple(f(int(z,16)) for z in q.split()) if q else None
def run():
    mode()
    cells,sites,union=load()
    # Verify the extraction metadata and raw camera before using it again.
    files={(v['group'],int(v['serial']),int(v['rep']),v['tag']):v['sha'] for v in rows(R/'archive.csv')}
    old,six=focus()
    summary=[]
    changed=[]
    samples=[]
    groups=[]
    bypoint=[]
    model_rows=[]
    for s in SER:
        requested=sorted(sites[s])
        cams={}
        for j,(g,r) in enumerate(FRAMES):
            assert sha(read(fname(g,s,r,'globals')))==files[g,s,r,'globals']
            cams[j]=camera(s,g,r)
        event_counts={(i,j):Counter() for i,j in PAIRS}
        loc_counts={g:Counter() for g in [*GROUPS,'cross']}
        for k in requested:
            focuscase=old[k]['case'] if s==558 and k in old else ''
            addr=dict(**hist(s,k),w_case=focuscase,f_six=int(s==558 and k in six))
            rows_k={}
            raw=[cells[s,j][k] for j in range(8)]
            for j,(g,r) in enumerate(FRAMES):
                rec=output(cells[s,j],k,cams[j])
                rows_k[j]=rec
            variants=defaultdict(list)
            derived=set()
            for i,j in PAIRS:
                g=unit(i,j)
                u,v=raw[i],raw[j]
                a,b=rows_k[i] or {},rows_k[j] or {}
                d=delta(u[:15],v[:15],u[15],v[15])
                variants[g].append(d)
                event_counts[i,j].update(d)
                if d['derivative']:derived.update([i,j])
                if d['aux'] or d['main']:
                    signed_bg=signed(u[15],v[15])
                    quadv=[group(cells[s,t],k) for t in [i,j]]
                    qnorm=angle(floats(u[10:13]),floats(v[10:13]))
                    qray=angle(hexv(a.get('glass_model_from_read_n')),hexv(b.get('glass_model_from_read_n')))
                    hrv=angle(hexv(a.get('h_n_bits')),hexv(b.get('h_n_bits')))
                    frv=angle(hexv(a.get('f_n_bits')),hexv(b.get('f_n_bits')))
                    delta_f=f(v[13])-f(u[13])
                    visible_equal=all(a.get(c)==b.get(c) and a.get(c)!=None for c in ['x_visible','y_visible'])
                    changed.append(dict(comparison=g,first=i%4,second=j%4,**addr,key_a=hex8(u[0]),key_b=hex8(v[0]),
                                        quad_a=quadv[0],quad_b=quadv[1],
                                        fields=' '.join(n for n in NAMES if d['word_'+n]),
                                        bgra_a=textjoin(color(u[15])),bgra_b=textjoin(color(v[15])),
                                        dB=signed_bg[0],dG=signed_bg[1],dR=signed_bg[2],dA=signed_bg[3],mainZ_equal=int(u[16]==v[16]),
                                        normal_deg=qnorm,calc_f_deg=frv,calc_h_deg=hrv,glass_model_deg=qray,
                                        fp_delta=delta_f,visible_derivatives_equal=int(visible_equal),**d))
            assert bool(k in union[s])==any(d['aux'] or d['main'] for values in variants.values() for d in values)
            for g,deltas in variants.items():
                scoped=[i for i in range(8) if g=='cross' or FRAMES[i][0]==g]
                cnt=stats_from_site(deltas)
                loc_counts[g].update(cnt)
                if cnt['aux'] or cnt['main'] or focuscase:
                    bypoint.append(dict(comparison=g,**addr,
                        n_pairs=sum(d['main'] or d['aux'] for d in deltas),
                        d_pairs=sum(d['derivative'] for d in deltas),
                        c_pairs=sum(d['main'] for d in deltas),
                        same_pair_dc_pairs=sum(d['main_and_derivative'] for d in deltas),
                        quad_groups=' '.join(sorted({group(cells[s,j],k) for j in scoped})),
                        **cnt))
            for j,rec in rows_k.items():
                if not rec:continue
                g,r=FRAMES[j]
                within=stats_from_site(variants[g])
                cross_n=stats_from_site(variants['cross'])
                model_rows.append(dict(group=g,rep=r,**addr,
                         der_same_process_site=within['derivative'],der_cross_site=cross_n['derivative'],
                         involved_der_pair=int(j in derived),**rec))
        for (i,j),stat in event_counts.items():
            relevant=['globals',*SAVED[1:],*DEPTH,'planar']
            g0,r0=FRAMES[i]
            g1,r1=FRAMES[j]
            mismatch=' '.join(t for t in relevant if files[g0,s,r0,t]!=files[g1,s,r1,t])
            summary.append(dict(comparison=unit(i,j),serial=s,first=i%4,second=j%4,input_or_depth_or_planar_diff=mismatch,
                        **{k:stat[k] for k in NS+['word_'+n for n in NAMES]}))
        for group_id,cnt in loc_counts.items():
            groups.append(dict(comparison=group_id,serial=s,
                        **{k:cnt[k] for k in NS+['word_'+n for n in NAMES]}))
    save('pairs.csv',summary)
    save('sites.csv',groups)
    save('selected.csv',bypoint)
    if changed:save('changed.csv',changed)
    else:put('changed.csv','comparison,first,second,serial,x,y\n')
    save('model.csv',model_rows)
    strata=[]
    for g in ('both',*GROUPS):
        records=[x for x in model_rows if g=='both' or x['group']==g]
        strata.extend([dict(group=g,stratum=label,**metrics(val)) for label,val in [
            ('all',records),
            ('focus',[x for x in records if x['w_case']]),
            ('W8',[x for x in records if x['w_case']=='both']),
            ('F6',[x for x in records if x['f_six']]),
            ('W29',[x for x in records if x['w_case']=='aux_only']),
            ('W221',[x for x in records if x['w_case']=='neither']),
            ('within_der',[x for x in records if x['der_same_process_site']]),
            ('cross_der',[x for x in records if x['der_cross_site']]),
            ('touched_der',[x for x in records if x['involved_der_pair']]),
            ('mixed_quad',[x for x in records if x['quad']=='multiple']),
            ('single_quad',[x for x in records if x['quad']=='single'])]])
    save('precision.csv',strata)
    save('visible.csv',[dict(axis=axis,neighbour=cls,rows=len(val),exact=sum(x[axis+'_exact'] or 0 for x in val),
                            different=sum(x[axis+'_exact']==0 for x in val),
                            peak_abs=max((x[axis+'_max_abs'] for x in val if x[axis+'_max_abs'] is not None),default=None))
                        for axis in ('x','y') for cls in ('same','other','edge','empty')
                        for val in [[x for x in model_rows if x[axis+'_pair']==cls]]])
if __name__=='__main__':run()
