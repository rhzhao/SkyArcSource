import os,patch,verify as v
b=patch.frozen(os.environ['A'])
v.cpu_schedule(b,v.variants(b,patch.transform_height),v.variants(b,patch.transform_prefetch))
