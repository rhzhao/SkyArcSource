import check as x
s=(x.B/'hardware.metal').read_text()
c=x.c
split=x.patch.transform(s,"split")
on=x.patch.transform(s)
def restore(a,n):return c._edit(a,c._func(a,n),c._func(split,n))
def test(name,o):
 b=x.host(s,split,o,x.patch.transform_pair(s),x.patch.transform_serial(s),x.glass_patch.transform(s))
 x.fixture(b,name,True)
test('near',restore(restore(on,"crags"),"ridge_color"))
test('ridge_color',restore(restore(on,"crags"),"f4Slopes"))
test('crags',restore(restore(on,"ridge_color"),"f4Slopes"))
test('blend',restore(restore(restore(on,'ridge_color'),'crags'),'f4Slopes'))
