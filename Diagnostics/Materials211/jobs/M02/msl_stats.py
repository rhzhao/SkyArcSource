"""Static call-site counts per function in base vs M02 hardware.metal."""
import re, sys
def fn(path, name):
    t = open(path).read(); m = re.search(r'\n[^\n]* ' + name + r'\(\n', t); i = m.start(); return t[i:t.index('\n}\n', i)]
NOISE = re.compile(r'\bnoise\(')
for n in ['swell', 'sea_fs', 'sea_vs', 'landscape']:
    for tag, p in [('base', sys.argv[1]), ('M02', sys.argv[2])]:
        b = fn(p, n)
        c = dict(lines=b.count('\n'), sqrt=b.count('sqrt('), carrier=b.count('packet(') + b.count('carrier('), noise=len(NOISE.findall(b)),
                 fbm=b.count('fbm('), gradient=b.count('gradient('), sample=b.count('.sample('), branches=b.count(' if ('))
        print(f"{n:9s} {tag:4s} " + ' '.join(f"{k}={v}" for k, v in c.items()))
