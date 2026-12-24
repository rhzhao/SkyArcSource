from struct import pack, unpack
from math import floor
def f(x):
    return unpack('f',pack('f',x))[0]
def adj(x,k):
    return unpack('f',pack('I',unpack('I',pack('f',x))[0]+k))[0]
def mat(x):
    if x in (33,34,35): return 'exact'+str(x)
    if 38<=x<=45: return 'rib' if x==45 else 'other wall'
    return 'paving'
for m in (33,34,35,45):
    for k in (-1,0,1):
        a=adj(m,k)
        print(a,mat(a),round(a))
seed=723899
table=[]
for i in range(65536):
    seed=(1664525*seed+1013904223)&0xffffffff
    table.append((seed>>24)/255)
def blend(x):
    v=f(f(x+.13)-x)
    return f(f(v*v)*f(3-f(2*v)))
def repair(x,y):
    a,b=blend(x),blend(y)
    return sum(table[((y+j)%256)*256+(x+i)%256]*u*v for i,u in enumerate((1-a,a)) for j,v in enumerate((1-b,b)))
d=f(3.77)
y=32.
z=-3302.
j=floor(f(z/f(7.55)))
for i in range(500,800):
    x=f(f(i*d)-y)
    p=f(x+y)
    a,b=f(p/d),f(p*f(1/d))
    if floor(a)!=floor(b) and abs(repair(floor(a),j)-repair(floor(b),j))>.4:
        print('XYZ',x,y,z,'Z cell',j,'divisor',d)
        for k in (-1,0,1):
            q=f(adj(x,k)+y)
            a,b=f(q/d),f(q*f(1/d))
            ra,rb=repair(floor(a),j),repair(floor(b),j)
            print('X,div,mul,repairA,repairB,delta factor',adj(x,k),a,b,ra,rb,.28*(rb-ra))
        break
else: raise AssertionError
print('glint pow',adj(1,-1)**68,1-adj(1,-1)**68)
print('joint at fp=1.8 gap=0', (1-(.155/.414)**2*(3-2*.155/.414))*.052/.207)
