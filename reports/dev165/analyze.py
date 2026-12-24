"""Summarize fixed and moving ABBA samples without assuming a frame rate."""
from pathlib import Path
from statistics import median, quantiles
from csv import writer, DictReader
import re

HERE = Path(__file__).resolve().parent
def stats(series):
    return round(median(series),5),round(quantiles(series, n=100,method="inclusive")[94],5)
def analyze():
    def read(name):
        return list(DictReader((HERE / "checks" / (name+".csv")).open()))
    with (HERE/"timing.csv").open("w") as rows, (HERE/"memory.csv").open("w") as mem:
        times, memory = writer(rows), writer(mem)
        times.writerow(["mode","view","version","n","ms_p50","ms_p95","encode_ms_p50","encode_ms_p95"])
        memory.writerow(["mode","sequence","version","max_rss_bytes","peak_footprint_bytes"])
        for mode,warm in [("fixed",60),("motion",90)]:
            by_run={}
            for run in "ABCD":
                name=mode+"-"+run
                by_run[run]=read(name)
                raw=(HERE/"checks"/(name+".log")).read_text()
                assert "test result: ok" in raw
                memory.writerow([mode,run,"before" if run in "AD" else "after",
                    *[int(re.search(r"(\d+)  "+label,raw)[1]) for label in ["maximum resident","peak memory"]]])
            for view in sorted({r["view"] for r in by_run["A"]}):
                for series, version in [("AD","before"),("BC","after")]:
                    samples=[]
                    for run in series:
                        parts=[r for r in by_run[run] if r["view"]==view]
                        assert [int(r['frame']) for r in parts]==list(range(2*warm+1))
                        samples.extend(parts[warm+1:])
                    data=[n for col in ["total_ms","encode_ms"] for n in stats([float(r[col]) for r in samples])]
                    times.writerow([mode,view,version,len(samples),*data])
    old,new=read("geometry-ref"),read("geometry-final")
    keys=["view","pages","indices","index_bytes","land_vertex_bytes"]
    assert len(old)==len(new)==45
    for a,b in zip(old,new):
        assert all(a[k]==b[k] for k in keys)
        assert int(a['vertex_bytes'])-int(b['vertex_bytes'])==67_633_848
if __name__=="__main__":
    analyze()
