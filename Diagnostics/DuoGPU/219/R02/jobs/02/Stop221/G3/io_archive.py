"""Only existing archive files are inputs. No hooks into the renderer."""
from pathlib import Path
from hashlib import sha256
import csv
import io
import json

JOB=Path(__file__).resolve().parent
D=JOB.parents[3]
PROOF="packages/dev221c/proof/src/graphics/src/apple/bench219"
LIBS=("hardware","daylight","clear_dusk","nocturnal","night")
LOCK={
    "reviews/measure/glass-stop-221.md":"4a33e34516fbf0f9a1ec53d12e535211abd13cb04123393feaf8671eba83a024",
    "images/b221/splitDiff1/maps.csv":"e15ac7a18414150f6ec85080ec908b01a6384fb66e6065d77743513c8dbf344b",
    "images/b221/splitDiff1/verify.json":"d08d3e8d3b96c0af75d6b1d45202e0f90e4531558ccefc69f349d054fb4b7b33",
    "images/b219/splitGlass.csv":"680f3c25062461682a01884beb02e8c1cdf8adede0b251c135261ba05c722bf6",
    "images/b220/gs01.csv":"bd7affb5d3293ed7136031cf2bfe8edfed8d16f78fe8cf2d0ce53676ab5b7091",
    "images/b221/splitG.csv":"68dbaeec0c37f996a91464c33d2ab1b2568e42575ca144436ba0fee6fccaafaa",
    "jobs/02/R1/G3/GS.hardware.diff":"e6a4019d9121f7dfeb0c9550858eae70d9029a9834a03b3308dc340a91fe899e",
    "jobs/02/R2/G3/fingerprints.json":"7993e005a5c4ed4eb4c7e31e7487e07f8ff2ca6899751cc72d667af3a7910617",
    "jobs/02/R2/G3/gi_production.json":"3779453026c4a6e35b387f5ee7e89f0759f7e298ddd748d44941ea87c701de37",
    "jobs/02/R3/G3/gc3_production.json":"6051415c853f9450020ff33f1b0b50eeff86a43e77433033720fccdd48c1f9b6",
    "baseline/A1.sha256":"03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513",
}


def need(ok,label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return sha256(data if isinstance(data,bytes) else data.encode()).hexdigest()


def archived(name,expected=None):
    file=D/name
    need(D in file.parents and file.resolve(strict=True)==file and
         file.relative_to(D).parts[0] in ("images","frames","jobs","reviews","packages","baseline"),
         "outside archive")
    if file.relative_to(D).parts[0]=="packages":
        need(D/PROOF in file.parents,"outside frozen source")
    content=file.read_bytes()
    need(sha(content)==(expected if expected is not None else LOCK[str(name)]),str(name))
    return content


def registry():
    a={n.split()[1]:n.split()[0] for n in archived("baseline/A1.sha256").decode().splitlines()}
    v219=json.loads(archived("jobs/02/R2/G3/fingerprints.json"))["production"]
    v220=json.loads(archived("jobs/02/R2/G3/gi_production.json"))["production"]
    v221=json.loads(archived("jobs/02/R3/G3/gc3_production.json"))["production"]
    need(v219["A"]==v220["A"]==v221["A"]=={str(i):a[n+".metal"] for i,n in enumerate(LIBS,1)},"A1")
    return {"A":v221["A"],"GS219":v219["GS"],"GIS220":v220["GIS"],
            "GCS221":v221["GCS3"],"GC221":v221["GC3"]}


def put(rel,text,emit):
    p=JOB/rel
    need(JOB==Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/02/Stop221/G3")
         and JOB in p.parents and p.resolve()==p,"unexpected output")
    if emit and not p.exists():
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("xb") as stream:
            stream.write(text.encode())
    need(p.read_bytes()==text.encode(),"archive mismatch "+rel)


def csv_text(rows):
    f=io.StringIO()
    w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()
