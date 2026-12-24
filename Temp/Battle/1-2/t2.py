from proto import *
for w,T in ((.12,30),(.3,60),(.2,40)):
    R=242/w
    # turn then roll out straight
    def pl(t,T1=T*.6):
        s=min(t,T1);p=V(137+R*(1-math.cos(w*s)),1800.,9380-R*math.sin(w*s));v=V(242*math.sin(w*s),0,-242*math.cos(w*s))
        return p+v*(t-s),v
    print(w);run_form(T,pl)
