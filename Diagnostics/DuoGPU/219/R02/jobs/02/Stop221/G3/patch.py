"""Reversible, in-memory source comparison only. No renderer API, writes or arm."""
from hashlib import sha256
from pathlib import Path
import json
import re


def _sha(data):
    return sha256(data.encode() if isinstance(data,str) else data).hexdigest()


def _change(src,diff,reverse=False):
    """Exactly one unified hunk, exact line and context. No fuzzy matching."""
    lines=diff.splitlines(True)
    if not (lines[0].startswith("--- ") and lines[1].startswith("+++ ")):
        raise ValueError("missing file headers")
    h=re.fullmatch(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n",lines[2])
    if not h or any(x[0] not in "+- " for x in lines[3:]):
        raise ValueError("expected one location")
    begin,n,end,m=map(int,h.groups())
    old=[x[1:] for x in lines[3:] if x[0]!="+"]
    new=[x[1:] for x in lines[3:] if x[0]!="-"]
    if begin!=end or n!=len(old) or m!=len(new):
        raise ValueError("invalid source range")
    if reverse:
        new,old=old,new
    data=src.splitlines(True)
    at=begin-1
    if at<0 or data[at:at+len(old)]!=old:
        raise ValueError("context mismatch")
    return "".join(data[:at]+new+data[at+len(old):])


def rejoin(src: str, *, reverse=False) -> str:
    """Consume one exact historical split, or undo one exact in-memory result."""
    root=Path(__file__).resolve().parent
    manifest=(root/"changes.json").read_bytes()
    if _sha(manifest)!="5dc9453a17b031ffc02c566c6e76e8f78b3eb30ed5a85f43315d5a422fe4a1ad":
        raise ValueError("source index drift")
    digest=_sha(src)
    rows=[r for r in json.loads(manifest) if r["joined" if reverse else "input"]==digest]
    if len(rows)!=1:
        raise ValueError("not an exact archived control for this direction")
    row=rows[0]
    raw=(root/row["patch"]).read_bytes()
    if _sha(raw)!=row["diff_sha256"]:
        raise ValueError("source delta drift")
    out=_change(src,raw.decode(),reverse)
    if _sha(out)!=row["input" if reverse else "joined"]:
        raise ValueError("unexpected reconstruction")
    return out
