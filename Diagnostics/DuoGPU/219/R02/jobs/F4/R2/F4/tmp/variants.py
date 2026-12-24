import check as x, re
s=(x.B/'hardware.metal').read_text()
b=x.host(s,x.patch.transform(s,"split"),x.patch.transform(s),x.patch.transform_pair(s),x.patch.transform_serial(s),x.glass_patch.transform(s))
for name,body in [
('exactA',x.host(s,x.patch.transform(s,"split"),x.patch.transform(s,'split'),x.patch.transform_pair(s),x.patch.transform_serial(s),x.glass_patch.transform(s))),
('tri-noinline',b.replace('inline float f4BedTriangle','__attribute__((noinline)) float f4BedTriangle')),
('tri-volatile',b.replace('    return ((d.x + d.y)', '    volatile float result = ((d.x + d.y)').replace('((c - a) * d.y));','((c - a) * d.y));\n    return result;')),
('tri-stage',re.sub(r'(d[xz]) = (f4.*?\)) - (f4.*?\));',r'float f4P=\2; float f4N=\3; \1=f4P-f4N;',b)),
]:
 x.fixture(body,name,True)
