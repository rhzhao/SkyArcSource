import math
def mul(p,q):
    a,b,c,d=p;e,f,g,h=q
    return [d*e+a*h+b*g-c*f, d*f-a*g+b*h+c*e, d*g+a*f-b*e+c*h, d*h-a*e-b*f-c*g]
H=math.radians(90)/2;P=math.radians(2)/2
q=mul(mul([0,math.sin(-H),0,math.cos(-H)],[math.sin(P),0,0,math.cos(P)]),[0,0,0,1])
print(q,sum(x*x for x in q))
