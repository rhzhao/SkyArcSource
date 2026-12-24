"""R8 CPU counterexamples only. No optimized shader, no PSO or runtime switch.
All operation boundaries in the reference are explicit. The round-to-nearest
binary32 model and chosen smoothstep/mix implementations are CPU fixtures.
They do not model an actual Metal lowering or prove device equivalence.
"""
import csv
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import product
import math
import struct
from assemble import D,ROOT,LIBS,rows,table,digest,write
from patch import _function

E=ROOT/'evidence'
def f(x):return struct.unpack('>f',struct.pack('>f',x))[0]
def u(x):return struct.unpack('>I',struct.pack('>f',x))[0]
def val(x):return struct.unpack('>f',struct.pack('>I',x))[0]
def bits(x):return '%08x'%u(x)
def adj(x):return [val(u(x)+i) for i in (-1,0,1)]
def add(x,y):return f(f(x)+f(y))
def sub(x,y):return f(f(x)-f(y))
def mul(x,y):return f(f(x)*f(y))
def div(x,y):return f(f(x)/f(y))
def sat(x):return min(1.,max(0.,f(x)))
def smooth(a,b,x):
    t=sat(div(sub(x,a),sub(b,a)))
    return mul(mul(t,t),sub(3.,mul(2.,t)))
def mix(x,y,t):return add(x,mul(sub(y,x),t))
def sq(x):return mul(x,x)
def fract(x):return sub(x,math.floor(f(x)))
def dot(a,b):return add(mul(a[0],b[0]),mul(a[1],b[1]))
def finite(a):return all(math.isfinite(x) for x in a)

def provenance():
    raw=(D/'baseline/218.sha256').read_bytes()
    assert digest(raw)=='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    refs={s[66:]:s[:64] for s in raw.decode().splitlines()}
    loaded=[]
    for n,need in [
        ('apple/inputs.rs',['pub const NOISE: u64 = 0;','pub const REPEAT: u64 = 0;',
         'pub const BLOCKS: u64 = 4;', 'const NOISE_SIDE: u32 = 256;',
         'MTLPixelFormat::RG8Unorm, 2, &noise()', 'MTLSamplerMinMagFilter::Linear',
         'MTLSamplerMipFilter::NotMipmapped','MTLSamplerAddressMode::Repeat',
         'repeat: sampler(d, true)','enc.set_fragment_texture(i, Some(t))',
         'enc.set_fragment_sampler_state(i, Some(s))','enc.set_fragment_buffer(slot::BLOCKS']),
        ('apple/frame.rs',['session.map_or(0., |v| v.weather as f32)','quality as f32','rev.origin[3] = 1.']),
        ('apple/scene.rs',['u.climate[0] == 0. && u.atmosphere[0] == 0.','city.reflection_grid()','Inputs::new(d, heights, &ridge, &blocks)','self.inputs.bind(e)']),
        ('world/reflection.rs',['self.shells.iter().chain(&self.screens)','Vec2::splat(7.)','lights.len() as f32 / 256.',
                                'assert!(end < 1 << 24)','data[at + 2] = b.tint;'])]:
        key='graphics/src/'+n
        path=D/'baseline/src218'/key
        assert digest(path.read_bytes())==refs[key]
        src=path.read_text()
        for marker in need:
            loaded.append((key,refs[key],src[:src.index(marker)].count('\n')+1,marker))
    write(E/'bindings.csv',table('source sha line literal',loaded))
    loci=[]
    for lib in LIBS[:3]:
        file=lib+'.metal'
        s=(ROOT/'split'/file).read_text()
        a=(ROOT/'off'/file).read_text()
        for sig in ('float sat','float sq','float noise3_','float mass','metal::float3 wind_coord',
                    'float sun_visibility','metal::float3 street_contact'):
            fn=_function(s,sig)
            assert fn==_function(a,sig)
            loci.append((lib,sig,s[:s.index(fn)].count('\n')+1,digest(fn)))
        wind=_function(s,'metal::float3 wind_coord')
        assert wind.count('+ metal::float3(0.0, 42.0, 3.81);')==2
        assert 'return ((p_8 + drift) * metal::float3(0.00037, 0.00064, 0.00037)) + metal::float3(0.0, 42.0, 3.81);' in wind
        assert 'constant float HIGH = 3760.0;' in s
        assert '((0.59 * _e1) + (0.26 * _e6)) + (0.125 * _e12)' in s
        assert 'metal::smoothstep(0.463, 0.695, _e26 + (_e30 * 0.052)) * (0.43 + (0.058 * _e38))' in s
        assert 'visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));' in s
        assert 'metal::smoothstep(1480.0, 2400.0, dist_7)' in s
        fs=_function(s,'fragment facade_fsOutput facade_fs')
        for slot in ('noise_tex [[texture(0)]]','repeat_samp [[sampler(0)]]','blocks [[buffer(4)]]'):
            assert slot in fs
        for sig,marker in (('inline metal::float4 f1_landscape','float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);'),
                           ('inline F1Surface f1_forward','metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);')):
            fn=_function(s,sig)
            assert fn.count(marker)==1
            if 'contact' in marker:
                assert fn.count('_e2549')==2 and 'c_23 = _e2551 * _e2549.x;' in fn
                assert 's_22.paint.w >= 24.0' in fn and 's_22.paint.w <= 28.0' in fn
            loci.append((lib,sig,s[:s.index(fn)+fn.index(marker)].count('\n')+1,digest(fn)))
    write(E/'anchors.csv',table('library split_function split_line body_sha',loci))
    face=rows(E/'inherited/face_inventory.csv')
    candidates=[]
    for k in (0,61,46,48,24,25,26,27,28):
        part=[r for r in face if int(r['k'])==k and r['source'].endswith('/06.z')]
        assert len(part)<=1
        r=part[0] if part else {}
        candidates.append((k,int(r.get('faces',0)),int(r.get('dome_count',0)),r.get('dome_witness_0',''),'NA'))
    assert [r[2] for r in candidates[:4]]==[11282,1693,759,2707]
    write(E/'dome_candidates.csv',table('k district06_faces dome_faces witness0 pixel_coverage',candidates))
    print('PASS 218 binding source and three independent FS anchor sets. No upload or runtime receipt.')

@dataclass(frozen=True)
class Proof:
    # Model-only premises, deliberately absent by default.
    publication:int=0
    resource:int=0
    held:bool=False
    finished:bool=False
    immutable:bool=False
    legal:bool=False
    arithmetic:bool=False
    def valid(self):
        return (self.resource==self.publication and self.resource>0
                and self.held and self.finished and self.immutable and self.legal and self.arithmetic)

SYNTHETIC=Proof(7,7,True,True,True,True,True)
def invalid():
    yield 'no receipts',Proof()
    for k,v in [('publication',8),('resource',0),('held',False),('finished',False),
                ('immutable',False),('legal',False),('arithmetic',False)]:
        yield k,replace(SYNTHETIC,**{k:v})

# Only the scalar outputs of the unchanged noise3_ are supplied here. They
# come from a synthetic callback, never from a read of device texture data.
def projected(p,sun,clock,wind,afterglow):
    if not finite((*p,*sun,clock,*wind)) or sun[1]<=0: return None
    try:
        t=max(0.,div(sub(2600.,p[1]),sun[1]))
        q=[add(x,mul(d,t)) for x,d in zip(p,sun)]
        scale=(.00037,.00064,.00037)
        if afterglow:
            w=[add(mul(x,h),o) for x,h,o in zip(q,scale,(0.,42.,3.81))]
        else:
            shear=mul(sub(q[1],2560.),.00034)
            drift=[sub(mul(a,clock),mul(b,1.54)) for a,b in
                   zip((add(9.6,mul(shear,5.)),.25,-3.2),(wind[0],0.,wind[1]))]
            w=[add(mul(add(x,d),h),o) for x,d,h,o in zip(q,drift,scale,(0.,42.,3.81))]
        layers=[tuple(mul(x,r) for x in w) for r in (1.,2.16,4.48)]
        # Also check the floor/offset UV arithmetic of the omitted fetch,
        # even though no actual sample is made or inferred on CPU.
        for xyz in layers:
            base=list(map(math.floor,xyz))
            a=[mul(mul(fract(x),fract(x)),sub(3.,mul(2.,fract(x)))) for x in xyz]
            uv=[div(add(add(add(base[j],mul(s,base[2])),a[j]),.5),256.) for j,s in enumerate((37.,17.))]
            if not finite((*xyz,*uv)):return None
        return layers
    except (OverflowError,ValueError,ZeroDivisionError):
        return None

def partial(n0,n1):return add(mul(.59,n0),mul(.26,n1))
def shadow(mass,weather):
    x=add(mass,mul(weather,.052))
    s=smooth(.463,.695,x)
    return s,sub(1.,mul(s,add(.43,mul(.058,weather))))

def cloud_gate(p,proof,weather=0.,main=True,part=3.5,rt=1.,day=True,sun=True,height=27.,coords=True):
    return (proof.valid() and main and part==3.5 and rt==1. and day and sun
            and math.isfinite(height) and height<f(3760.) and coords and u(weather)==0
            and math.isfinite(p) and (p<=f(5/16) or p>=f(23/32)))

def cloud_sequence(noise,proof,weather=0.,*,bounds=(-1/32,33/32),error=0.,
                   format_ok=True, sampler_ok=True,subresource_ok=True,coordinates_ok=True, endpoints_ok=True):
    # A fixture certificate is supplied before any sample. It neither comes
    # from nor inspects the third return. No claim about real hardware.
    n0=noise(1.)
    n1=noise(f(2.16))
    p=partial(n0,n1)
    valid=(format_ok and sampler_ok and subresource_ok and endpoints_ok and coordinates_ok
           and finite(bounds) and -1/32<=bounds[0]<=bounds[1]<=33/32
           and math.isfinite(error) and 0.<=error<1/128)
    if valid and cloud_gate(p,proof,weather):
        return shadow(p,weather)
    n2=noise(f(4.48))
    return shadow(add(p,mul(.125,n2)),weather)

def traces():
    traces=[]
    for p in (.25,5/16,.4,.65,23/32,.8):
        n0=div(sub(p,mul(.26,.5)),.59)
        n1=.5
        assert partial(n0,n1)==f(p)
        for n2 in (0.,1.):
            expected=shadow(add(f(p),mul(.125,n2)),0.)
            for label,proof,kwargs in [
                 ('original',Proof(),{}),('conditional',SYNTHETIC,{}),
                 ('stale',replace(SYNTHETIC,resource=6),{}),
                 ('wrong format',SYNTHETIC,dict(format_ok=False)),
                 ('unknown sampler',SYNTHETIC,dict(sampler_ok=False)),
                 ('subresource missing',SYNTHETIC,dict(subresource_ok=False)),
                 ('invalid projection',SYNTHETIC,dict(coordinates_ok=False)),
                 ('unknown clamp',SYNTHETIC,dict(endpoints_ok=False)),
                 ('outside bound',SYNTHETIC,dict(bounds=(-.1,1.))),
                 ('strict error breach',SYNTHETIC,dict(error=1/128))]:
                seen=[]
                def sample(scale):
                    assert scale==[1.,f(2.16),f(4.48)][len(seen)]
                    seen.append(scale)
                    return (n0,n1,n2)[len(seen)-1]
                result=cloud_sequence(sample,proof,**kwargs)
                assert tuple(map(u,result))==tuple(map(u,expected))
                assert len(seen)==(2 if label=='conditional' and (p<=5/16 or p>=23/32) else 3)
                traces.append((label,n0,n1,n2,bits(p),len(seen),bits(result[0]),bits(result[1])))
    write(E/'cloud_sequences.csv',table('case n0 n1 n2 prefix_bits reads step_bits final_bits',traces))
    print('PASS 120 ordered cloud traces including missing resource, sampler, format and arithmetic certificates')

def cloud():
    # Rational envelope includes the entire proposed error budget. It is a
    # precondition to test and is not inferred from the synthetic inputs.
    lo=Fraction(5,16)+Fraction(33,32)/8+Fraction(1,128)
    hi=Fraction(23,32)-Fraction(1,32)/8-Fraction(1,128)
    assert float(lo)<f(.463) and float(hi)>f(.695)
    assert smooth(.463,.695,float(lo))==0. and smooth(.463,.695,float(hi))==1.
    original=(1566.,27.,-2814.)
    # No drift or projection for a point on the cloud plane. Both paths
    # must include the final y/z translation before scaling the next layer.
    for glow in (False,True):
        test=projected((0.,2600.,0.),(0.,1.,0.),0.,(0.,0.),glow)
        assert list(map(bits,test[0])) == ['00000000','422ea7f0','4073d70a']
        assert test[2] == tuple(mul(x,4.48) for x in test[0])
    print('PASS both wind branches retain y=42 and z=3.81 translation before layer scaling')
    projections=[]
    for label,sun,seconds,wind,glow in [
        ('day',(.2,.8,.55),13.,(.4,-.1),False),('low',(.7,.001,.7),37.,(4.,2.),False),
        ('drift',(.2,.8,.55),23.,(-.4,.9),False),('afterglow',(.2,.8,.55),13.,(.4,-.1),True),
        ('horizon',(1.,0.,0.),1.,(0.,0.),False),('tiny',(1.,val(1),0.),1.,(0.,0.),False),
        ('bad wind',(.2,.8,.55),0.,(math.inf,0.),False)]:
        coords=projected(original,sun,seconds,wind,glow)
        assert (coords is None)==(label in ['horizon','tiny','bad wind'])
        projections.append((label,sun[1],seconds,*wind,glow,repr(coords) if coords else 'reject','unproven'))
    write(E/'cloud_projection.csv',table('case sun_y clock wind_x wind_z afterglow three_noise_coordinates device_sampling',projections))
    # Test the ordered 0.59/0.26 prefix, then sample at 4.48 only in the full
    # leg or when the gate declines. Keep actual smoothstep and suffix in both.
    channels=[i/16 for i in range(17)]+[-1/32,33/32]
    prefixes={partial(x,y) for x,y in product(channels,repeat=2)}
    test_edges=[*adj(5/16),*adj(23/32),f(.4),f(.65)]
    rows_out=[]
    total=cut=0
    for p,n2 in product(sorted(prefixes|set(test_edges)),channels):
        mass=add(p,mul(.125,n2))
        full=shadow(mass,0.)
        may=cloud_gate(p,SYNTHETIC)
        trial=shadow(p if may else mass,0.)
        assert tuple(map(u,full))==tuple(map(u,trial))
        assert abs(float(mass)-(p+.125*n2))<1/128
        assert not cloud_gate(p,Proof())
        total+=1
        cut+=int(may)
        if p in test_edges and n2 in (-1/32,0.,1.,33/32):
            rows_out.append((bits(p),p,n2,may,bits(full[0]),bits(trial[0]),bits(full[1]),bits(trial[1])))
    write(E/'cloud_edges.csv',table('p_bits p n2 conditional_gate full_step trial_step full_shadow trial_shadow',rows_out))
    rejects=[]
    for label,cert in invalid():
        assert not cloud_gate(.25,cert)
        rejects.append((label,'no premise','A'))
    for kw in [dict(weather=-0.),dict(weather=val(1)),dict(weather=1.),dict(weather=math.nan),
               dict(main=False),dict(part=3.51),dict(rt=0.),dict(day=False),dict(sun=False),
               dict(height=3760.),dict(height=math.nan),dict(coords=False)]:
        assert not cloud_gate(.25,SYNTHETIC,**kw)
        rejects.append((repr(kw),'domain','A'))
    for p in [math.nan,math.inf,-math.inf]:
        assert not cloud_gate(p,SYNTHETIC)
        rejects.append((repr(p),'partial','A'))
    write(E/'cloud_rejections.csv',table('counterexample category route',rejects))
    wrong=[]
    for label,p,n2,w in [('middle lower',.40,1.,0.),('middle upper',.65,1.,0.),
                         ('weather',5/16,1.,1.),('bad upper channel',5/16,2.,0.),
                         ('bad lower channel',23/32,-1.,0.)]:
        full=shadow(add(p,mul(.125,n2)),w)[1]
        skipped=shadow(f(p),w)[1]
        assert u(full)!=u(skipped)
        wrong.append((label,f(p),n2,w,bits(full),bits(skipped),'forbidden'))
    write(E/'cloud_counterexamples.csv',table('broken_premise p n2 climate_x full unsafe_omit action',wrong))
    print('PASS cloud bounds',float(lo),float(hi),'synthetic pairs',total,'conditional endpoint',cut,
          'uncredentialed cuts 0, rejects',len(rejects),'unsafe witnesses',len(wrong))


# A CPU list is a tuple of triples (center+axis.x, extent+axis.y, tint).
# The header's fractional y stores lamp count, NOT another box.
L=sub(1.,f(.61))
def shell(x=0.,y=0.,z=0.,dx=2.,dy=1.,dz=2.,c=1.,s=0.,screen=False):
    return tuple(map(f,(x,y,z,c))),tuple(map(f,(dx,dy,dz,s))),(0.,0.,0.,-1. if screen else 1.)

def inspect_cell(p,distance):
    if not finite((*p,distance)) or distance<0.:return 'invalid'
    if distance>2400. or p[1]>126. or max(abs(p[0]),abs(p[2]))>=24576.:return 'early'
    ix,iz=[int(div(add(p[i],24576.),64.)) for i in (0,2)]
    if ix>=768 or iz>=768:return 'invalid'
    return ix+768*iz

def header(start,packed,limit,boxes):
    if not finite((start,packed)) or not (0<=packed and 768*768<=start<1<<24):return False
    if start!=int(start) or int(packed)!=len(boxes):return False
    lamps=mul(fract(packed),256.)
    return lamps==int(lamps) and int(start)+3*int(packed)+int(lamps)<=limit<1<<24

def contact_term(p,box):
    b,h,tint=box
    if tint[3]<0.: return None
    q=(sub(p[0],b[0]),sub(p[2],b[2]))
    along=(dot(q,(b[3],h[3])),dot(q,(-h[3],b[3])))
    gap=(max(sub(abs(along[0]),h[0]),0.),max(sub(abs(along[1]),h[2]),0.))
    above=sub(sub(p[1],b[1]),h[1])
    below=sub(sub(b[1],h[1]),p[1])
    weight=mul(sub(1.,smooth(0.,1.2,above)),sub(1.,smooth(1.,4.,below)))
    edge=max(gap)
    key=fract(dot((b[0],b[2]),(.1721,.2941)))
    apron=add(3.85,mul(key,.78)) if h[1]>6. or min(h[0],h[2])>10. else add(1.22,mul(key,.94))
    path=mul(sub(1.,smooth(sub(apron,.25),add(apron,.31),edge)),weight)
    width=add(2.46,mul(key,.97))
    garden=mul(sub(1.,smooth(sub(width,.38),width,edge)),weight)
    planted=mul(garden,add(.52,mul(.48,key)))
    reach=min(f(4.99),max(f(1.65),mul(h[1],.49)))
    length=f(math.sqrt(add(sq(gap[0]),sq(gap[1]))))
    outer=sq(sub(1.,sat(div(length,reach))))
    contribution=sub(1.,mul(mul(.61,weight),outer))
    return contribution,path,planted,weight,outer,reach

def legal(boxes,p):
    # Synthetic producer-side validation used ONLY to manufacture counterexamples.
    # A shader cannot infer that unvisited boxes are valid from the first hit.
    for box in boxes:
        if any(not finite(v) for v in box) or min(box[1][:3])<0.:return False
        try: t=contact_term(p,box)
        except (ValueError,OverflowError):return False
        if t is not None:
            _,_,_,w,z,r=t
            if not (finite(t) and 0.<=w<=1. and 0.<=z<=1. and f(1.65)<=r<=f(4.99)):return False
    return True

def eligible(tag,only_x=True,main=True,part=3.5):
    return main and only_x and part==3.5 and (24.<=tag<=28. or tag==46. or tag==48.)

def loop(boxes,p,distance,allow):
    x,y,z=1.,0.,0.
    used=paid=0; absorbed=0
    if inspect_cell(p,distance)=='early':return (x,y,z),0,0,0
    assert inspect_cell(p,distance)!='invalid'
    for j,box in enumerate(boxes):
        used+=1
        t=contact_term(p,box)
        if t is None: continue
        value,path,planted,w,q,r=t
        assert 0<=w<=1 and 0<=q<=1 and f(1.65)<=r<=f(4.99) and L<=value<=1.
        y=max(y,path)
        z=max(z,planted)
        x=min(x,value)
        if allow:
            paid+=1
            if u(x)==u(L):
                absorbed=j+1
                break
    fade=smooth(1480.,2400.,distance)
    return (mix(x,1.,fade),mix(y,0.,fade),mix(z,0.,fade)),used,paid,absorbed

def boxes():
    p=(0.,0.,0.)
    full=shell()
    shade=shell(x=1.)
    mask=shell(screen=True)
    near=shell(y=-1.0002)
    far=shell(x=8.)
    rotated=shell(x=3.,z=-1.,dx=1.5,dz=1.,c=.6,s=.8)
    tall=shell(dy=19.,dx=11.,dz=12.)
    below=shell(y=3.5)
    shapes=[full,shade,mask,near,far,rotated,tall,below]
    assert bits(L)=='3ec7ae14' and f(1.65)<1.65 and f(4.99)<4.99
    assert u(f(.39))==u(L) # coincidence on this rounding model, not the admission rule
    counts=[0]*5
    distances=[0.,*adj(1480.),1790.,*adj(2400.)]
    # Enumerate ordered short streams. No sorting, regrouping or hoist.
    for length in range(4):
        for stream in product(shapes,repeat=length):
            start=768*768
            n=len(stream)
            lamps=255
            assert header(start,add(n,lamps/256.),start+3*n+lamps,stream)
            assert legal(stream,p)
            for d in distances:
                a,whole,_,_=loop(stream,p,d,False)
                b,seen,cmp,stop=loop(stream,p,d,SYNTHETIC.valid() and eligible(46.))
                assert u(a[0])==u(b[0]) and seen<=whole
                assert not stop or seen==stop
                for i,v in enumerate((1,cmp,stop>0,seen<whole,whole-seen)):counts[i]+=v
    report=[]
    for label,stream in [('empty',()),('mask then full',(mask,full,far,shade)),
                         ('last',(far,near,full)),('no exact',(near,rotated,below)),
                         ('full first',(full,near,rotated,shade)),('mask only',(mask,mask))]:
        for d in distances:
            a,n,_,_=loop(stream,p,d,False)
            b,seen,cmp,stop=loop(stream,p,d,True)
            assert u(a[0])==u(b[0])
            report.append((label,bits(d),d,len(stream),n,stop,seen,cmp,n-seen,bits(a[0]),bits(b[0])))
    write(E/'box_lengths.csv',table('case distance_bits distance boxes original_iterations first_absorb_1 trial_iterations paid_checks trailing_boxes full_x trial_x',report))
    # Partial can be only two binary32 steps above L. A later legal box wins.
    early=loop((near,),p,0.,False)[0][0]
    later=loop((near,full),p,0.,False)[0][0]
    assert u(early)==u(L)+2 and u(later)==u(L)
    original=loop((full,shade),p,0.,False)[0]
    cut=loop((full,shade),p,0.,True)[0]
    assert u(original[0])==u(cut[0]) and u(original[2])!=u(cut[2])
    # Leaving off the mix can break the x consumer even after a valid minimum.
    faded=loop((full,shade),p,1790.,False)[0][0]
    assert u(faded)!=u(L)
    # These two values model a breach of the required invariant, NOT a claim
    # that this is how Metal implements smoothstep or arithmetic.
    breach=sub(1.,mul(mul(.61,adj(1.)[-1]),1.))
    assert breach<L
    mask_value=loop((mask,far),p,0.,False)[0][0]
    assert mask_value==1.
    wrong=[('epsilon stop',later,early),('full xyz consumer z',original[2],cut[2]),
           ('drop final mix',faded,L),('bad weight extrapolation',breach,L),
           ('ignore excluded screen',mask_value,L)]
    assert all(u(a)!=u(b) for _,a,b in wrong)
    write(E/'box_counterexamples.csv',table('broken_premise baseline_bits unsafe_bits baseline unsafe',
            [(name,bits(a),bits(b),a,b) for name,a,b in wrong]))
    denied=[]
    for name,cert in invalid():
        assert not cert.valid()
        result,k,_,_=loop((full,shade),p,0.,cert.valid())
        assert k==2 and result==original
        denied.append((name,'ordinary','no early exit'))
    for tag in [24.,24.5,25.,26.,27.,28.,46.,48.]:
        assert eligible(tag) and not eligible(tag,only_x=False) and not eligible(tag,main=False)
    for tag in [adj(24.)[0],adj(28.)[-1],*adj(46.)[::2],*adj(48.)[::2],47.,math.nan]:
        assert not eligible(tag)
        denied.append((str(tag),'nonrecipient','no early exit'))
    for bad in [shell(y=math.nan),shell(dx=-1.),shell(c=math.inf),shell(x=3.e38)]:
        assert not legal((full,bad),p)
        denied.append((repr(bad),'invalid tail','reject bad resource'))
    for start,packed,limit in [(589824,2.,589829),(589824,2.+1./256,589830),(589824,3.,589833),
                               (589824.5,2.,589831),(589824,2.1,589831),(589824,math.nan,589831)]:
        assert not header(start,f(packed),limit,(full,shade))
        denied.append((repr((start,packed,limit)),'header','reject bad resource'))
    # Guarding abs(p) < 24576 alone cannot prove a valid tile: binary32
    # addition rounds the last interior coordinate up to the edge.
    edge=adj(24576.)[0]
    assert edge<24576. and div(add(edge,24576.),64.)==768.
    assert inspect_cell((0.,0.,edge),0.)=='invalid'
    assert inspect_cell((0.,0.,24576.),0.)=='early'
    denied.append((repr(edge),'rounded tile 768','no access in fixture'))
    write(E/'box_rejections.csv',table('case reason action',denied))
    print('PASS box lists x distances: cases, checks, floor, nonempty tail, skipped synthetic boxes',counts)
    print('PASS L',bits(L),'near',bits(early),'bad weight',bits(breach),'unsafe',len(wrong),'denied',len(denied))
    print('No real list, GPU sample, arithmetic premise or SIMD coverage inferred. No route enabled.')

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    provenance()
    cloud()
    traces()
    boxes()
