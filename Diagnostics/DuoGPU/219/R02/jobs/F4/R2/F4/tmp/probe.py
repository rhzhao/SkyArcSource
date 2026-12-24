import check as x
s=(x.B/'hardware.metal').read_text()
body=x.host(s,x.patch.transform(s,"split"),x.patch.transform(s),x.patch.transform_pair(s),x.patch.transform_serial(s),x.glass_patch.transform(s))
x.fixture(body,"hardware",True)
