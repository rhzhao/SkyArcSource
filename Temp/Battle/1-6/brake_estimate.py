# Level sea-level deceleration estimate from the constants in airframe.rs / propulsion.rs. Dry ISA.
import math
rho,a,T=1.225,340.29,288.15
S=[(39,.0082,.035,2.36,.82)]*2+[(6.4,.0088,.02,2.2,.8)]*2+[(8.3,.0088,.045,1.85,.78)]*2+[(30,.0052,.045,1.45,.72),(14,.0076,0,.85,.65)]
def eng(s,ab,M,v):
    r=1+.2*M*M; p=r**3.5; eta=.988-.014*M*M
    md=124*(p*eta/.988)*min(1.1,max(.7,(r)**-.5))*(.24+.76*s**.62)
    pi=1.18+2.72*s**1.12; npr=max(1.03,pi*eta*p)
    g=math.sqrt(max(.01,1-npr**-.24812)/(1-3.8532**-.24812))
    return md*(g*(116000/124*s**.69+40000/124*ab)-v)
def run(gain,cut,lever,m=24200.,v=250.,brake=True):
    dt=1/120; act=0.; t=0.
    def tgt(th,M): f=.065+.055*M; return f+(1-f)*min(1,th/.8)
    s=tgt(lever,v/a); ab=0
    while v>125 and t<120:
        th=0 if cut else lever; M=v/a
        s+=(tgt(th,M)-s)*1.85*1.45*dt
        if brake: act+=(1-act)*4*dt
        q=.5*rho*v*v; D=sum(A*(c+b*gain*act) for A,c,b,_,_ in S)*q
        CL=m*9.80665/(q*108); D+=q*108*CL*CL/(math.pi*2.1*.79)
        v+=(2*eng(s,ab,M,v)-D)/m*dt; t+=dt
    return t if v<=125 else None,v
for g,c,l in [(1,1,.62),(2,1,.62),(1,1,.8),(2,1,.8),(2,0,.62),(1,0,.62)]: print("gain",g,"cut",bool(c),"pla",l,run(g,c,l))
