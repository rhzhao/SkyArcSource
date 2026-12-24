"""Text-only index. Keys do not confer build membership, even if all five slots match."""
from pathlib import Path
import json

from build_index import directory_slots, read
from frozen_inputs import Archive, D, parse, sha
from grade_pin import LIBS, FINAL
from verify import check

HERE=Path(__file__).resolve().parent
PEER=HERE/"evidence/peer/f1-r7"
R7_BATCH="3c6b2202ee151172efae93fb94cd3f106363332a1c1d756350d2e72580fdd229"
TOOLS={
    "entrycheck.py":"5ffd6ba69933e39a6a9f690ffaff8c7d90d2714d2590b8f9ca811ab5cbbcf9d8",
    "apply219.py":"3a0653e96563fa7d8ca3f7a49120d0a301e2e13bd3092f69454b8f7416786908",
    "msl219.py":"5d9ad1b519ad8cb06c1bb2e4ebb92e2e87b02a0e686f1f308f6fcb69f3bdeebe",
    "grade.py":FINAL,
    "gradelock.py":"e60005b748b3f5713417f1a381a4839ff6301d9f2cb7dddf29851449ebe5452e",
}
A1="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"


def incoming():
    # Read peer data as bytes only. The pinned batch includes each basename and original output.
    data={p.name:p.read_bytes() for p in sorted(PEER.iterdir()) if p.is_file() and not p.is_symlink()}
    check(len(data)==14 and sha(b"".join(n.encode()+b"\0"+b for n,b in data.items()))==R7_BATCH,
          "unexpected R7 entry batch")
    base=D/"baseline"
    for line in read(base/"A1.sha256",A1).decode().splitlines():
        pin,name=line.split("  ",1)
        read(base/"A1"/name,pin)
    return data


def check_peer(root):
    for k,h in TOOLS.items():
        read(root/k,h)
    for name,data in incoming().items():
        read(root/"evidence/f1-entry-r7"/name,sha(data))


def text_key(report,patch,mode,slots):
    check(report["tool"]=="entrycheck R7" and report["tools"]==TOOLS, "checker drift")
    check(report["patch_sha256"]==patch and report["mode"]==mode and report["night_a1"] is False
          and report["out_sha256"]==slots and report["verdict"] is True,"wrong text context")
    check("一致 磁盘目录走 check_set（含目录杂项与冻结值比对）FAIL 0 条" in report["lines"]
          and "入口二静态 FAIL 0 条，入口一契约 FAIL 0 条" in report["lines"]
          and "一致 磁盘上的五库与补丁现场产物逐字节相同（5/5）" in report["lines"],
          "missing disk or contract check")
    context=dict(tools=TOOLS,A1=A1,patch=patch,mode=mode,night_policy="chain",
                 options=["package","check_set","no_waivers"],
                 directory=[[k+".metal",slots[k]] for k in LIBS])
    return sha(json.dumps(context,sort_keys=True,separators=(",",":")).encode())


def entries(row, old_path, folder, patch, batch, r6):
    old=old_path.read_bytes()
    check(old==r6.raw("M1/evidence/"+old_path.name),"wrong R6 historical record")
    previous=parse(old)
    slots=row["slots"]
    check(previous["out_sha256"]==slots and previous["mode"]==row["mode"]
          and previous["patch_sha256"]==row["patch_sha256"],"wrong R6 text context")
    drift=[name for name in TOOLS if previous["tools"].get(name)!=r6.files["M1/"+name]]
    check(set(drift)=={"msl219.py","entrycheck.py","gradelock.py"},"unexpected R6 tool history")
    family="main" if row["family"]=="F" else row["family"]
    filename=family+"-"+row["mode"]+".json"
    raw=batch.pop(filename)
    current=parse(raw)
    check(Path(current["patch"])==patch and directory_slots(folder)==slots,"wrong patch path or frozen files")
    key=text_key(current,row["patch_sha256"],row["mode"],slots)
    row.update(peer_entry="R7_STATIC_REPORT_ONLY",peer_sha256=sha(raw),text_key=key,
               peer_function_differences=current["night_diff_functions"],
               R6=dict(status="HISTORICAL_ONLY",sha256=sha(old),tools=previous["tools"],
                       missing_or_different=drift,final_checker=r6.files["M1/msl219.py"]),
               build_inherited=False,execution_bytes_attested=False)
