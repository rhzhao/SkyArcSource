"""O3 第六步：把建议的速度门槛套回历史四趟组，并用实测单趟波动做检出力模拟。
新门槛：一组 ABBA 加一组 BAAB，共 4 对；去首秒真实上屏 FPS 四对同向，且均值 >= max(1% 基线, 2.5×四对均值标准误)。
旧门槛的一致性条件见 t2_pairs.py。输入 blocks.csv。"""
import csv, itertools, statistics as S, random
P='/Volumes/SkyArcStorage/Temp/Review1221/O3/'
b=[x for x in csv.DictReader(open(P+'blocks.csv'))]
f=lambda x,k: float(x[k])
def gate(p,base):
    m=S.mean(p); se=S.stdev(p)/len(p)**.5; same=all(v>0 for v in p) or all(v<0 for v in p)
    return same and abs(m)>=max(.01*base,2.5*se), m, se
def order(x): return 'ABBA' if x['arms'] in('AFFA','FFRFRF','FFCFCF') else 'BAAB' if x['arms']=='FAAF' else None
def rows(sel): return [x for x in b if sel(x) and x['cut1_fps_gain']]
def run(name,L,need):
    ok=n=0
    for x,y in itertools.combinations(L,2):
        if x['batch'][:4]!=y['batch'][:4] and not name.startswith('F 冷却'): continue
        if x['p']!=y['p']: continue
        if need and {order(x),order(y)}!={'ABBA','BAAB'}: continue
        p=[f(z,k) for z in (x,y) for k in('cut1_fps_pair1','cut1_fps_pair2')]
        g,m,se=gate(p,(f(x,'cut1_fps_base')+f(y,'cut1_fps_base'))/2); n+=1; ok+=g
        if name.startswith('F'): print('  ',x['block'],'+',y['block'],'均值 %.2f 标准误 %.2f %s'%(m,se,'过' if g else '不过'))
    print(name,'组合',n,'过',ok)
run('A 同码 221',rows(lambda x:x['new']=='A' and x['batch']=='B221'),False)
run('A 同码 220',rows(lambda x:x['new']=='A' and x['batch']=='B220'),False)
run('F 221 同时段 ABBA+BAAB',rows(lambda x:x['new']=='F' and x['batch']=='B221'),True)
run('F 冷却 227+229',rows(lambda x:x['new']=='F' and x['block'] in('r3','five4')),True)
random.seed(1); N=20000
print('检出力（基线 39.2 FPS；单趟标准差 0.127 为 180 秒冷却实测，0.24 为跨四个构建的保守值）')
for sd in (.127,.24,.5):
    o=[]
    for d in (0,.2,.4,.6,.8,1.0,1.5,2.5):
        k=0
        for _ in range(N):
            p=[random.gauss(d,sd*2**.5) for _ in range(4)]; g,m,_=gate(p,39.2); k+=g and m>0
        o.append('%+.1f FPS %.0f%%'%(d,100*k/N) if d else '0 误放行 %.2f%%'%(100*k/N))
    print(' 单趟 SD',sd,' | '.join(o))
