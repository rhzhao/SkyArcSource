import re, sys, hashlib
sys.path.insert(0,'/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render020/msl')
import trees
A=open('/Volumes/SkyArcStorage/Diagnostics/0.10.19/metal/variants/A.metal').read()
out=trees.apply(A)
fa=out.index('fragment tree_fsOutput tree_fs('); fe=out.index('\n}\n',fa)
print(out[out.index('metal::float4 tree_daylight('):out.index('{\n',out.index('metal::float4 tree_daylight('))+2])
print(out[fe-400:fe+3])
# brace/paren balance of the helper and new tree_fs
h=out[out.index('metal::float4 tree_daylight('):out.index('struct tree_fsInput {')]
for o,c in ('{}','()','[]'): assert h.count(o)==h.count(c),(o,c)
assert out.count('{')-A.count('{')==out.count('}')-A.count('}')
print('baseline ok', len(A),'->',len(out), hashlib.sha256(out.encode()).hexdigest()[:16])
# helper idempotence guard
try: trees.apply(out); print('FAIL reapply')
except AssertionError as e: print('reapply rejected:', e)

# --- simulated new Dev: renumber all _eN, bump name suffixes, and rewrite the no-sun branch ---
def renum(s):
    s=re.sub(r'\b_e(\d+)\b',lambda m:'_e%d'%(int(m.group(1))+37),s)
    return s
B=renum(A)
for old,new in (('d_16','d_17'),('pos_5','pos_6'),('n_33','n_34'),('k_15','k_16'),('pigment_1','pigment_2'),('lateral_4','lateral_5'),('toward','toward_1')):
    B=re.sub(r'(?<![\w.:])'+old+r'\b',new,B)
nb=re.search(r'    bool (_e\d+) = at_night\(g\);\n    if \(\1\) \{\n.*?\n    \}\n',B[B.index('fragment tree_fsOutput tree_fs('):],re.S).group(0)
newbranch='''    float _e9001 = twilight(g);
    bool _e9002 = g.sun.w == 0.0;
    if (_e9002) {
        metal::float3 _e9003 = metal::mix(pigment_2 * metal::float3(0.014, 0.036, 0.078), pigment_2 * metal::float3(0.05, 0.04, 0.06), _e9001);
        metal::float3 _e9004 = fog(_e9003 * (0.71 + (0.29 * point.y)), s.p, g, noise_tex, repeat_samp, sky_volume);
        return tree_fsOutput { tonemap(_e9004) };
    }
'''
assert B.count(nb)==1; B=B.replace(nb,newbranch)
outB=trees.apply(B)
assert newbranch in outB
fb=outB.index('fragment tree_fsOutput tree_fs('); print(outB[outB.index('\n}\n',fb)-260:outB.index('\n}\n',fb)+3])
# equivalence of generated tree_fs call modulo renaming
ca=out[out.index('    return tree_fsOutput { tree_daylight('):].split('\n')[0]
cb=outB[outB.index('    return tree_fsOutput { tree_daylight('):].split('\n')[0]
print(ca); print(cb)
assert out[out.index('metal::float4 tree_daylight('):out.index('struct tree_fsInput {')]==outB[outB.index('metal::float4 tree_daylight('):outB.index('struct tree_fsInput {')]
print('new-dev simulation ok')

# --- negatives: daylight tail semantics changed must be rejected ---
def neg(label, old, new, base=A):
    fa=base.index('fragment tree_fsOutput tree_fs(')
    i=base.index(old,fa); m=base[:i]+new+base[i+len(old):]
    try: trees.apply(m); print('FAIL accepted:',label)
    except AssertionError as e: print('rejected', label, '->', str(e)[:60])
neg('constant','(0.34 * ','(0.35 * ')
neg('canopy radius','(d_16 < 620.0)','(d_16 < 640.0)')
neg('swap fog arg','fog(lit_9, s.p,','fog(lit_9, pos_5,')
neg('ambiguous rename','float larch = ','float larch_1 = 0.0; float larch = ')
neg('extra shadow','mask = _e244 * _e243;','mask = _e244 * _e243 * _e243;')
neg('no discard','metal::discard_fragment();','')
neg('no anchor','float incidence = metal::dot(','float incidence = metal::dot(-')

# --- compose with render019 shadow (town_sun replacement, same signature) ---
sys.path.insert(0,'/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render019')
try:
    from msl import shadow
    S=shadow.apply(A); print('shadow on 190 ok; compose:', trees.apply(S).count('town_occluder('))
except AssertionError as e: print('render019 shadow does not match 190 baseline:', e)
