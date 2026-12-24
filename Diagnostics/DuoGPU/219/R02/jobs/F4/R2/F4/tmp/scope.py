from safe import *
s0=reads(orig,['_e1315','_e1254'])
s0=x.patch._guard(c,s0,'_e1612','flats != 0.0 && (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)) != 0.0')
def sub(s1,i):
 l1=next(z for z in a.splitlines() if f' {i} = ' in z)
 l2=next(z for z in s1.splitlines() if f' {i} = ' in z)
 return s1.replace(l2,l1)
def att(s1):
 term="(1.0 - ((0.19 * metal::smoothstep(0.42, 0.76, _e1173)) * rock_3))"
 return s1.replace(term,"f4Attenuation").replace("    float f4OutcropWeight =",f"    float f4Attenuation = {term};\n    float f4OutcropWeight =")
if __name__=="__main__":
 test("s0",s0,fold)
 test("att",att(s0),fold)
 pre=s0.replace(block+"\n","").replace('    metal::float2 _e1605 =',block+'\n    metal::float2 _e1605 =')
 test("wear",sub(pre,'_e1619'),fold)
 test("grain",sub(pre,'_e1624'),fold)
