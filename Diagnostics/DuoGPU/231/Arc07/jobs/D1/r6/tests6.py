"""Offline analytical fixtures; no R6 payloads."""
from solve6 import *
def run():
    guard();geom=load_geometry()
    results=[];allowed=drawtable()
    k=0x80000000|(32<<24)|(7<<19)|(238440//3)
    p=(1.,1.,-10.)
    dx=(1.,0.,0.);dy=(0.,-1.,0.);n=normal(dx,dy,p)
    assert n==(0.,0.,1.)and normal(dy,dx,p)==n and normal32(dx,dy,p)==n
    assert abs(footprint(dx,dy)-math.sqrt(2.))<1.e-12 and foot32(dx,dy)==vf(math.sqrt(2.))
    a=(k,*(fu(x)for x in (*p,*dx,*dy,*n,footprint(dx,dy),32.)))
    rgb=(10,20,30,255);c=(k&0x7fffffff,*([0]*14))
    assert validate_vec(a,'N',allowed)=='valid'and validate_vec(c,'C',allowed)=='valid'
    def write(label,expected,result):
        assert expected==result,(label,expected,result)
        results.append((label,expected,result))
    def dif(b,new='N',newrgb=rgb,z=1):
        flags=field_cmp(a,b,rgb,newrgb,1,z,'N',new)
        return '+'.join(k for k in ['surface','derivative',*SLICES,'mainZ','main']if flags[k])
    def tweak(i,v):return tuple(v if j==i else u for j,u in enumerate(a))
    write('same','',dif(a))
    write('surface','surface',dif(tweak(0,k+1)))
    write('normal_flag','derivative',dif(tweak(0,k&0x7fffffff)))
    for name,(i,j)in SLICES.items():
        for index in range(i,j):
            v=tweak(index,a[index]^1)
            validate_vec(v,'N',allowed)
            write(name+'_'+str(index),name,dif(v))
    write('signed_zero','dx',dif(tweak(5,0x80000000)))
    write('color_only','main',dif(a,newrgb=(11,20,30,255)))
    write('depth_only','mainZ',dif(a,z=2))
    write('compare_C','',dif(c,new='C'))
    null=tuple([0]*15)
    zeros=field_cmp(null,null,rgb,(10,20,31,255),1,1,'N','N')
    write('color_without_stamp',1,zeros['main_only'])
    no_n=field_cmp(a,c,rgb,rgb,1,1,'N','C')
    write('missing_in_C',True,all(no_n[t]is None for t in ('derivative',*SLICES)))
    def invalid(name,vector,expected,kind='N'):
        try:validate_vec(vector,kind,allowed)
        except ValueError as e:write(name,expected,str(e))
        else:raise AssertionError(name)
    for tag,value in [('nan',0x7fc00000),('infinity',0x7f800000),('negative_infinity',0xff800000)]:
        invalid(tag,tweak(10,value),'nonfinite')
    invalid('paint_tag_false',tweak(14,fu(33.)),'rounding')
    invalid('reserved',tweak(0,k|(127<<24)),'reserved')
    invalid('wrong_page',tweak(0,k-(7<<19)),'page')
    invalid('wrong_tag',tweak(0,k+(1<<24)),'tag')
    invalid('page_extent',tweak(0,k|524287),'page_index')
    invalid('outside_draw',tweak(0,k&~524287),'draw')
    invalid('C_high',a,'C_high','C')
    invalid('C_payload',(c[0],1,*([0]*13)),'unused','C')
    invalid('truncated',a[:-1],'attachment_size')
    for name,z in [('inside',[k]*4),('diagonal',[k,k,k,k+1]),('other_edge',[k,k,k,0]),('diagonal_plus_other',[k+1,k,0,0])]:
        write('block_'+name,name,classify(z))
    put('selftest.csv','case expected observed',results)
    print('pass',len(results),'scalar and malformed-input cases')
if __name__=='__main__':run()
