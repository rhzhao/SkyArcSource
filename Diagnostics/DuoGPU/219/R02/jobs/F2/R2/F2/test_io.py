"""Test isolated publication under the assigned R2 job only, retaining diagnostics."""
from pathlib import Path
from unittest.mock import patch as mock
import tempfile
import patch
import group_gate
import reproduce

def run():
    base=patch.baseline()
    job=Path(__file__).resolve().parent
    if (job!=base.parent/"jobs/F2/R2/F2" or (job/"tmp").resolve()!=job/"tmp"
            or not __debug__):
        raise ValueError("this write test needs the assigned R2 scratch directory")
    here=Path(tempfile.mkdtemp(dir=job/"tmp",prefix="io-"))
    out=here/"F2"
    # Use synthetic short files, never touch D/work.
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
    def blocked(fn,*args):
        try:
            fn(*args)
        except ValueError:
            return
        raise AssertionError("unprotected destination")
    blocked(patch._publish,out,data)
    for bad in (base,base/"src218",job/"src218",base.parent/"work",base.parent/"reviews",
                Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine")):
        blocked(reproduce.output_path,base,bad)
    blocked(patch.apply,job)
    blocked(patch.apply,job,"split","F2")
    blocked(patch.apply,job,"on","FS")
    blocked(patch.apply,job,"on","G")
    print("PASS injected #3 failure, no visible partial group, retained quarantine, retry, overwrite and output guards")
    print(here)


if __name__=="__main__":
    run()
