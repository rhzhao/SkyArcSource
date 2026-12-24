from terrain import *
def helper():
    srcworld=src(B/'src/world.rs')
    mesh=piece(srcworld,'impl Mesh {\n    pub(crate) fn face','    // Sort static landmarks')+'}\n'
    lenses=piece(srcworld,'fn outfit07() -> Mesh','/// Complete the trimmed rear silhouette')
    lenses='fn extra_lenses(m:&mut Mesh){\n'+piece(lenses,'    for side in','    m\n}')+'}\n'
    cov=piece(src(B/'src/world/kovik.rs'),'pub(super) fn port_clear','fn tree(')
    port=B/'assets/atlas154/port.bin'
    digest(port)
    cov=exact(cov,'../../assets/atlas154/port.bin',str(port))
    constants=''
    for k,p in [('JET','arc09.mesh'),('OUTFIT','outfit.mesh'),('FUSED','atlas152/fused.z')]:
        digest(B/'assets'/p)
        constants+=f'const {k}:&str="{B}/assets/{p}";\n'
    return mesh+lenses+cov+constants
def other():
    guard()
    nora=read(R/'228/F406/runs/r6-day-F/data/nora.csv')
    for s in {int(r['serial'])for r in read('points.csv')}|set(FIX):
        assert nora[s-1]['aircraft']=='Arc07'and float(nora[s-1]['gear'])==0
    for p in [S/'frame.rs',S/'scene.rs',S/'route/nora.rs',G,B/'src/world/reflection.rs']:digest(p)
    source='#[allow(private_interfaces)] mod cpu{\ninclude!("'+str(T/'scan.rs')+'");\n'+helper()+'\ninclude!("'+str(T/'other.rs')+'");}\nfn main(){cpu::run()}\n'
    with open('other_cpu.rs','x')as f:f.write(source)
    compile_tool(Path('other_cpu.rs'),'other_cpu')
    store('other.sha256')
    print('other census',read('others.csv')[-1])
if __name__=='__main__':other()
