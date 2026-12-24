"""Regenerate isolated I2 source tree and patches using only the frozen 218 and I2 payload."""
import difflib
import hashlib
import runpy
from pathlib import Path
import patch

HERE=patch.HERE
S=patch.D/'baseline/src218'


def diff(name,old,new):
    return ''.join(difflib.unified_diff((old or '').splitlines(True),new.splitlines(True),
                   fromfile='/dev/null' if old is None else 'a/'+name,tofile='b/'+name,n=3))


def emit(files,directory,patch_name):
    delta=[]
    for name,(before,after) in files.items():
        out=HERE/directory/name
        out.parent.mkdir(parents=True,exist_ok=True)
        patch.atomic_write(out,after)
        delta.append(diff(name,before,after))
    patch.atomic_write(HERE/patch_name,''.join(delta))


def main():
    payload={}
    for k in (*patch.FILES,patch.RENDER):
        original=(S/k).read_text() if k!=patch.METER else None
        payload[k]=original,patch.transform(k,original)
    emit(payload,'full','changes.patch')
    import ledger_patch
    flight=payload[patch.FLIGHT][1]
    emit({patch.FLIGHT:(flight,ledger_patch.transform(flight))},'ledger/full','ledger.patch')
    import use_patch
    render=payload[patch.RENDER][1]
    emit({patch.RENDER:(render,use_patch.transform(render))},'use/full','use.patch')
    import motion_patch
    trial=payload[patch.TRIAL][1]
    emit({patch.TRIAL:(trial,motion_patch.transform(trial))},'motion/full','motion/changes.patch')
    if (HERE/'map_patch.py').is_file():
        tool=runpy.run_path(str(HERE/'map_patch.py'))
        files={}
        for name in tool['FILES']:
            original=payload[name][1] if name in payload else (S/name).read_text() if (S/name).exists() else None
            files[name]=original,tool['transform'](name,original)
        emit(files,'opt-in','map.patch')
        import cause_patch
        render=files[patch.RENDER][1]
        emit({patch.RENDER:(render,cause_patch.transform(render))},'cause/full','cause.patch')


if __name__=='__main__':
    main()
