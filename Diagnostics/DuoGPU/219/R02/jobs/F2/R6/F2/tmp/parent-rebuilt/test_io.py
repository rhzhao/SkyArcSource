"""Sandboxed file failure tests. Use --scratch below an authorized job/tmp."""
from pathlib import Path
from unittest.mock import patch as mock
import argparse
import shutil
import tempfile
import patch
import group_gate
import reproduce
from verify import BUILDS


def blocked(fn,*args,**kwargs):
    try:
        fn(*args,**kwargs)
    except ValueError:
        return
    raise AssertionError("unprotected destination")


def run(base, scratch):
    if not __debug__:
        raise ValueError("assertions required")
    scratch = reproduce.output_path(base, scratch)
    if "tmp" not in scratch.relative_to(base.parent/"jobs").parts or not scratch.is_dir():
        raise ValueError("requires an existing job tmp directory")
    here=Path(tempfile.mkdtemp(dir=scratch,prefix="io-"))
    out=here/"F2"
    data={file:file.encode() for file in group_gate.LIBRARY.values()}
    original=Path.open
    def fail_third(self,*args,**kw):
        if self.name=="clear_dusk.metal" and args and args[0]=="xb":
            raise OSError("injected error before #3")
        return original(self,*args,**kw)
    with mock.object(Path,"open",fail_third):
        try:
            patch._publish(out,data)
        except RuntimeError as exc:
            assert "F2_GROUP_FAILED" in str(exc) and isinstance(exc.__cause__,OSError)
        else:
            raise AssertionError("missed write failure")
    assert not out.exists()
    held=list(here.glob(".F2-pending-*"))
    assert len(held)==1 and len(list(held[0].iterdir()))==2
    hashes=patch._publish(out,data)
    assert not group_gate.inspect_group(out,hashes)
    assert group_gate.inspect_group(held[0],hashes)
    blocked(patch._publish,out,data)
    for bad in (base,base/"src218",scratch/"src218",base.parent/"work",base.parent/"reviews"):
        blocked(reproduce.output_path,base,bad)
    # All fixtures beneath here. No project tree or real work clone involved.
    mirror=here/"sandbox"
    fixture=mirror/"baseline"
    fixture.mkdir(parents=True)
    for filename in ("A1.sha256","218.sha256"):
        shutil.copyfile(base/filename,fixture/filename)
    shutil.copytree(base/"A1",fixture/"A1")
    work=mirror/"work"
    blocked(patch.apply,work/"clone",baseline_dir=fixture)
    work.mkdir()
    link=here/"linked"
    link.symlink_to(mirror,target_is_directory=True)
    blocked(patch.baseline,link/"baseline")
    blocked(reproduce.output_path,base,link/"work"/"dst")
    blocked(patch._publish,link/"work"/"group",data)
    for v,(mod,sub,_) in BUILDS.items():
        for mode in ("split","on"):
            root=work/(v+"-"+mode)
            for filename in patch._WGSL:
                dst=root/filename
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(base/"src218"/filename,dst)
            linkroot=work/(root.name+"-link")
            linkroot.symlink_to(root,target_is_directory=True)
            for bad in (linkroot,link/"work"/root.name,here):
                blocked(mod.apply,bad,mode,baseline_dir=fixture)
            for slot in ("FS","G","GI","F"):
                blocked(mod.apply,root,mode,slot,baseline_dir=fixture)
            blocked(mod.apply,root,"off",baseline_dir=fixture)
            result=mod.apply(root,mode,baseline_dir=fixture)
            assert result==group_gate.reference(v,mode)
            folder=Path("graphics/src/apple/bench219/F2")
            assert not group_gate.inspect_group(root/folder,result)
            assert group_gate.inspect_group(linkroot/folder,result)
            assert group_gate.inspect_group(link/"work"/root.name/folder,result)
            for other,_,_ in BUILDS.values():
                blocked(other.apply,root,"split" if mode=="on" else "on",baseline_dir=fixture)
            assert not group_gate.inspect_group(root/folder,result)
            print(v,mode,"PASS fresh F2 only, five pinned sources, parent/leaf redirection blocked, no reuse")
    for name in data:
        (out/name).rename(here/name)
        (out/name).symlink_to(here/name)
    assert group_gate.inspect_group(out,hashes)
    print("PASS injected #3, quarantine, retry, missing work, overwrite, linked inputs, outputs and members")
    print(here)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--baseline",type=Path)
    args=parser.parse_args()
    run(patch.baseline(args.baseline),args.scratch)
