from shared5 import *
def full():
    guard()
    p=A/'full5.rs';digest(p);digest(T/'scan.rs')
    command='#[allow(private_interfaces)]mod cpu{include!("'+str(T/'scan.rs')+'"); include!("'+str(p)+'");}\nfn main(){cpu::run()}'
    cpu('full5',command)
    scans=keyed('count.csv','serial')
    for row in read('full_stats.csv'):
        s=int(row['serial']);assert row['triangles']==scans[s,]['drawn']
    print('whole-camera samples',19*H*W,'triangles',sum(int(r['triangles'])for r in read('full_stats.csv')))
    store('full.sha256')
if __name__=='__main__':full()
