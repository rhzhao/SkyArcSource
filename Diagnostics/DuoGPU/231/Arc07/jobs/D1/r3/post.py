"""Independent pointwise support and ideal-arithmetic post model, never a GPU reconstruction."""
from inputs import *
from functools import lru_cache
@lru_cache(12)
def image(name,s,layer,rep=0):
    path=M/name/('main'if layer=='main'else '')/f'{s}-{rep:04}.bgra'
    digest(path)
    return np.fromfile(path,'u1').reshape(H,W,4)
def linear(u):
    c=np.array(u,dtype='f8')/255.
    return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def packed(c):
    a=np.clip(c,0,1)
    return np.rint(255*np.where(a<=.0031308,12.92*a,1.055*a**(1./2.4)-.055)).astype('i4')
def rgb(a,x,y):return a[y,x,[2,1,0]].astype('i4')
def trial(a,x,y):
    # Pixel center is integral here. Ideal center interpolation, edge clamp.
    support={}
    def tap(u,v,term):
        i=int(np.floor(u));j=int(np.floor(v));r=u-i;t=v-j
        c=np.zeros(3)
        for ix,wx in ((i,1.-r),(i+1,r)):
            for iy,wy in ((j,1.-t),(j+1,t)):
                if wx*wy==0:continue
                row=max(0,min(H-1,iy));col=max(0,min(W-1,ix))
                support.setdefault((col,row),{})[term]=support.get((col,row),{}).get(term,0)+wx*wy
                c+=wx*wy*linear(rgb(a,col,row))
        return c
    def lum(q):return q[0]*.262+q[1]*.674+q[2]*.064
    c=tap(x,y,'C');m=lum(c)
    aa,b,f,h=[lum(tap(x+i,y+j,'D'))for i,j in [(-1,-1),(1,-1),(-1,1),(1,1)]]
    lo=min(m,aa,b,f,h);hi=max(m,aa,b,f,h)
    test=(hi-lo)-max(.03125,hi*.121);branch='off';u=v=0.
    if test>0:
        gx=f+h-aa-b;gy=aa+f-b-h
        scale=min(abs(gx),abs(gy))+max(.008,(aa+b+f+h)*.03125)
        u,v=np.clip(np.array([gx,gy])/scale,-6.,6.)
        narrow=(tap(x-u/6,y-v/6,'N')+tap(x+u/6,y+v/6,'N'))*.5
        broad=narrow*.5+(tap(x-u*.5,y-v*.5,'B')+tap(x+u*.5,y+v*.5,'B'))*.25
        clamp=lum(broad)<lo or lum(broad)>hi
        branch='narrow'if clamp else 'broad'
        c=c*.27+(narrow if clamp else broad)*.73
    edge=((x+.5)/W-.5)**2+((y+.5)/H-.5)**2
    c=(c*1.12-lum(c)*.12)*(1.012-.29*edge)
    assert all(max(abs(i-x),abs(j-y))<=3 for i,j in support)
    return packed(c),support,branch,u,v,test
def run():
    guard()
    for p in [B/'native_shaders.rs',S/'pipeline.rs',S/'scene.rs',D/'tools/metalstage/prepare.py']:digest(p)
    p=B/'shaders/post.wgsl';source=digest(p)
    for tree in ('labmac','labtap','labfc'):
        assert source==digest(D/f'work/{tree}/graphics/shaders/post.wgsl')
    obs=read('observations.csv')
    main=[r for r in obs if r['source']=='stage1'and r['triple']=='1'and r['layer']=='main']
    assert len(main)==8
    samples=[];errors=[];coverage=Counter()
    for row in main:
        l,r=row['left'],row['right'];s,cx,cy=xy(row)
        pl,pr=image(l,s,'post'),image(r,s,'post')
        ml,mr=image(l,s,'main'),image(r,s,'main')
        changed=[]
        for y in range(cy-4,cy+5):
            for x in range(cx-4,cx+5):
                a,b=rgb(pl,x,y),rgb(pr,x,y)
                al,sl,bl,ul,vl,el=trial(ml,x,y)
                ar,sr,br,ur,vr,er=trial(mr,x,y)
                d=b-a;ideal=ar-al
                real=int(d.any());pred=int(ideal.any());eq=int(np.array_equal(d,ideal))
                ll=''.join(sorted(sl.get((cx,cy),{})));rr=''.join(sorted(sr.get((cx,cy),{})))
                coverage[real,pred]+=1
                errors.append((s,l,r,x,y,cx,cy,real,pred,eq,max(abs(al-a)),max(abs(ar-b)),max(abs(ideal-d)),ll,rr))
                if real:changed.append((x,y));assert ll or rr
                if real or pred:samples.append((s,l,r,cx,cy,x,y,x-cx,y-cy,*d,*ideal,eq,bl,br,ll,rr,ul,vl,ur,vr,el,er))
        expected=[nums(t,'x y')for t in obs if t['source']=='stage1'and t['layer']=='post'and int(t['serial'])==s and t['left']==l and t['right']==r]
        assert sorted(expected)==sorted(changed)
    table('post_local.csv','serial left right x y main_x main_y measured model same_delta left_rgb_maxerr right_rgb_maxerr delta_maxerr left_support right_support',errors)
    table('post_examples.csv','serial left right main_x main_y x y dx dy dR dG dB ideal_R ideal_G ideal_B equal_delta left_branch right_branch left_support right_support left_gx left_gy right_gx right_gy left_threshold right_threshold',samples)
    rows=[];tags=[];fc=[]
    for r in read('points.csv'):
        s,x,y=xy(r)
        if r['class']!='fc':continue
        main=image('stage1-a',s,'main');post=image('stage1-a',s,'post')
        f=image('r3a-f',s,'post',1)
        assert np.array_equal(f,post)
        trial_rgb,support,branch,gx,gy,threshold=trial(main,x,y)
        for (i,j),terms in sorted(support.items()):
            tags.append((s,x,y,i,j,*[terms.get(k,0)for k in 'CDNB']))
        observed=rgb(f,x,y)
        fc.append((s,x,y,branch,gx,gy,threshold,len(support),max(max(abs(i-x),abs(j-y))for i,j in support),*observed,*trial_rgb,max(abs(observed-trial_rgb))))
    table('fc_taps.csv','serial x y source_x source_y center diagonal narrow broad',tags)
    table('fc_proxy.csv','serial x y branch gx gy threshold taps radius observed_R observed_G observed_B model_R model_G model_B maxerr',fc)
    store('post.sha256')
    print('pair-pixels',len(errors),'measured/model change',dict(coverage),'exact delta',sum(r[9]for r in errors),'on observed changes',sum(r[9]for r in errors if r[7]),'max channel residual',max(max(r[10:12])for r in errors))
    print('FC hypothetical F taps by path',Counter(r[3]for r in fc))
if __name__=='__main__':run()
