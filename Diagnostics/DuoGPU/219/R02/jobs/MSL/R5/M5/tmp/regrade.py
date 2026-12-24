from edit import *
sub("regrade.py",'def diagnostics(path):','''def partial_observations(report,row,shot):
    """Only compare raw bytes with matching frame inputs. Cannot repair the four-way conflict."""
    heads=row["headers"]
    runs={r["plane"]:r for r in report["runs"]}
    result={}
    for kind in ("E","C"):
        planes=("A-"+kind,"G-"+kind)
        left,right=[heads[k] for k in planes]
        fields=("serial","camera","quality","streaming","period","resources","content",
                "trace_generation","inputs_sha256","recorded_epoch")
        if any(left[k]!=right[k] for k in fields):
            result[kind]=dict(status="UNMATCHED")
            continue
        values=[]
        for plane in planes:
            run=runs[plane]
            name=shot+".gp219"
            raw=Path(run["dir"])/name
            check(digest(raw)==run["files"][name],"changed raw plane")
            a,meta,crc=wire.words(raw,plane,report["registry"])
            check(meta["run"]==run["run"] and meta["serial"]==row["serial"] and
                  crc==heads[plane]["payload_crc32"],"raw pair binding drift")
            values.append(a)
        result[kind]=dict(status="PARTIAL_RAW_ONLY",different_pixels=int(
                    (values[0]!=values[1]).any(axis=2).sum()),complete_four_planes=False)
    return result


def diagnostics(path):''')
sub("regrade.py",'            inputs_sha256=row["observed_input_digests"],dispatch=row["dispatch_differences"],','''            inputs_sha256=row["observed_input_digests"],dispatch=row["dispatch_differences"],
            partial_pairs=partial_observations(report,row,shot),''')
