"""Replay frozen R4 O2 code. Ablate only one gate at a time, never emit MSL."""
import os
import subprocess
import cpu
import check

def run(code,label):
    flags=cpu.FLAGS[-1]
    key=check.sha(code.encode()+" ".join(flags).encode())[:16]
    dest=check.T/("shore-"+key)
    env=dict(os.environ,TMPDIR=str(check.T),CLANG_MODULE_CACHE_PATH=str(check.T/"modules"))
    subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(dest)],
                   input=code.encode(),env=env,cwd=check.J,check=True)
    log=subprocess.check_output([str(dest)],env=env,cwd=check.J,text=True)
    print(label,key,*flags,flush=True)
    for line in log.splitlines():
        if line.startswith(("first Shore","Shore ","trace ","case7695 ")):
            print(line,flush=True)
    return log

def variant(raw,gates):
    base=raw.split("namespace split {")[1].split("namespace F4 {")[0]
    body=raw.split("namespace Shore {")[1].split("namespace Pave {")[0]
    current=body
    for key in ("1395","1536"):
        if key in gates: continue
        prefix="float _e"+key+" = "
        a=current.index(prefix)
        b=base.index(prefix)
        current=current[:a]+base[b:base.index(";",b)]+current[current.index(";",a):]
    return raw.replace(body,current)

def main():
    src=cpu.source("hardware",False,prior=True)
    old=cpu.frozen("terrain.log")
    assert "hardware terrain "+check.sha(src.encode()+" ".join(cpu.FLAGS[-1]).encode())[:16]+" -O2" in old
    for label,gates in (("both",("1395","1536")),("wetOnly",("1395",)),("grainOnly",("1536",)),("neither",())):
        log=run(variant(src,gates),label)
        if label=="both": assert log in old and "first Shore #7695" in log


def traced(raw,only=None):
    names=["_e1395","_e1399","wetline","gravel.x","tide","_e1536","close","grain_4","line_1",
           "_e1576.x","_e1584.x","fieldWear","_e1769.x","_e1770.x","_e1773.x","_e1799.x"]
    if only: names=[only]
    raw="float capture[2][16]; bool visited[2][16];\n"+raw
    for variant_id,begin,end in [(0,"void original(","namespace split {"),(1,"namespace Shore {","namespace Pave {")]:
        a=raw.index(begin);b=raw.index(end,a)
        section=raw[a:b]
        for j,name in enumerate(names):
            at=section.index(" "+name.split(".")[0]+" = ")
            idx=section.index(";",at)+1
            slot=f"[{variant_id}][{j}]"
            section=section[:idx]+" capture"+slot+"="+name+"; visited"+slot+"=true;"+section[idx:]
        raw=raw[:a]+section+raw[b:]
    raw=raw.replace("    int i=total++;","    int i=total++; if(i==7695){std::memset(visited,0,sizeof(visited));std::memset(capture,0,sizeof(capture));}")
    lines=['if(i==7695 && k==2){std::printf("case7695 footprint=%a dist=%a final=%08x/%08x %08x/%08x %08x/%08x\\n",fp,dist,bits(ca.x),bits(cb.x),bits(ca.y),bits(cb.y),bits(ca.z),bits(cb.z));']
    for j,name in enumerate(names):
        lines.append('std::printf("trace '+name+' reached=%d/%d bits=%08x/%08x\\n",visited[0][%d],visited[1][%d],bits(capture[0][%d]),bits(capture[1][%d]));'.replace('][%d]',']['+str(j)+']'))
    return raw.replace("        terrainErr[k]+=err;","\n".join(lines)+"}\n        terrainErr[k]+=err;")

if __name__=="__main__":
    main()
    raw=variant(cpu.source("hardware",False,prior=True),("1536",))
    for name in ("_e1576.x","_e1576.y","_e1584.x","_e1584.y","_e1645.x","_e1683.x","_e1699.x","_e1769.x","grain_4","_e1536","_e1799.x",None):
        run(traced(raw,name),"trace-"+(name or "all"))
