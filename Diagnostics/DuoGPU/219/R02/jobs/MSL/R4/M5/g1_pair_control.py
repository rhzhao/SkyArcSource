#!/usr/bin/env python3
"""Optional CPU cross-check with a pinned G1 R3 checkout. Toy q1 ray size only."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from unittest.mock import patch
import gi_negative
import gi_protocol as wire
from gi220 import verify_gi
from verify import NORA, check, digest
from audit import check_pair

PINS={
    "gc3_sources.py":"d15e5be4f2bb4c49d503cc502d1ba65ea41941149ba8ab845211db5bc0688a45",
    "decode.py":"9a42aa3030d64480f3fd6a532e978f29bc47b14d23aab30e9872e3d66c2b2023",
    "pair.py":"f51268ede61160a62f7ddbb15cd126822e94177d860ddafe4837188adca478c3",
}
PROGRAM="""import sys
sys.path.insert(0,sys.argv.pop(1))
import pair,decode
decode.SIZES[1]=(3,2)
pair.main()
"""


def main(g1):
    check(all(digest(g1/name)==sha for name,sha in PINS.items()),"unexpected G1 sources")
    tmp=wire.HERE/"tmp"
    tmp.mkdir(exist_ok=True)
    root=Path(mkdtemp(prefix="g1-pair-",dir=tmp))
    runs=[root/k for k in wire.PLANES]
    table=wire.family(variant="GC3")[0]
    with patch.dict(wire.SIZES,{1:(3,2)}):
        for key in wire.PLANES:
            gi_negative.make(root,key,table,east=True)
        for name,options in (("fixed",[]),("east",["--east"])):
            args=[sys.executable,"-I","-B","-c",PROGRAM,str(g1),"--variant","GC3","--build","221",*options,*runs]
            output=subprocess.check_output(args,cwd=root)
            (root/("pair-"+name+".json")).write_bytes(output)
            print("G1 synthetic",name,len(json.loads(output)))
        result,code=verify_gi(runs,root,NORA,table,east=True,pair_dir=root)
        check(code==2 and result["status"]=="REVIEW_REQUIRED" and len(result["frames"])==34
              and all("archive_pair_agrees" in row["proved"] for row in result["frames"].values()),
              "archive cross-check failed")
        print("OK G1 GC3 archive: q1 3x2 synthetic input, 34 unique frames, REVIEW_REQUIRED")
        path=root/"pair-east.json"
        bad=json.loads(path.read_bytes())
        bad[20]["install_serial"]+=1
        path.write_text(json.dumps(bad))
        try:
            check_pair(root,result)
        except ValueError as e:
            check("0570" in str(e),str(e))
            print("BLOCK",e)
        else:
            raise AssertionError("stale pair accepted")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
