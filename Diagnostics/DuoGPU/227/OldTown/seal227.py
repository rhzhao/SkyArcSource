from score3 import *
import shutil
d=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU227')
def valid():
    park,=list((P/'device').glob('ordinary-*/running.json'))
    require(load(park)['running'] and load(park.with_name('park.json'))['arguments']==[] and load(park.with_name('after.json'))['build']==225,'park')
    require((P/'STOP').is_file() and (H/'STOP').is_file(),'missing stop')
    require(set(x.name for x in (P/'runs').iterdir() if x.is_dir())==set(names)|{'r1-A','r1-FS','r2-F','r2-dusk-A','r2-dusk-FS','r2-dusk-F'},'unexpected run')
    for x in sorted((P/'runs').iterdir()):
        if not x.is_dir(): continue
        log=(x/'launch.log').read_text()
        r=load(x/'record.json')
        require(log.count('Duo done rows=')==1 and 'Duo done rows='+str(r['rows'])+' interrupted=false' in log,'no successful exit')
        if 'signal 15' in log:require(log.index('Duo done rows=')<log.index('signal 15'),'untimely stop')
        require('S07Library' not in log and 'S07GPU' not in log,'wrong path')
        data(x.name)
    for v in ['/Volumes/SkyArcStorage','/Volumes/VOL 2026']:require(Path(v).is_mount(),'volume '+v)
    return park
if __name__=='__main__':
    park=valid()
    put(d/'closed.json',dict(at=now(),evidence=str(park),ordinary=load(park),stop=sha(P/'STOP'),build=225,tests=10,legs=4,fixed=6,mounts_verified=True))
    with (d/'README.md').open('a') as out:
        out.write(f'\n## 退出记录\n\n原始控制台中，主机在收到完成行、取回文件后断开控制台，会留下 signal 15。核过十趟完成行先于断开，均为 interrupted=false。组前首次调度因主机函数同名提前退出，设备未启动该趟，改为显式引用后才启动。\n\n已写入[本批停止标记]({P}/STOP)，检查原有 07 停止标记仍在。重新启动时无实验参数，回读 Build 225，核对[普通入口进程]({park})。默认 A 根据启动参数与源码判断，恢复后未再抓帧。两卷保持挂载。\n')
    files=[p for p in P.rglob('*') if p.is_file() and 'tmp' not in p.relative_to(P).parts and not p.name.startswith('.')]
    for k in ('steady_windows.py','score.py','phone.py','common.py'):files.append(K/k)
    files.extend([Path(os.environ['W'])/'platform/Apple/duo-nora.py',Path(os.environ['W'])/'graphics/src/apple/lab218.rs'])
    files.extend(p for p in d.iterdir() if p.is_file() and p.name!='SHA256SUMS')
    with (d/'SHA256SUMS').open('x') as out:
        for p in sorted(files):out.write(sha(p)+'  '+str(p)+'\n')
    print('verified and archived',len(files))
