from edit import *
sub("audit.py",'        out.append(dict(serial=i,pose_sha256=fingerprint', '''        if "serial" in f:
            check(f["serial"]==str(i),why+" flight serial drift")
        out.append(dict(serial=i,pose_sha256=fingerprint''')
sub('gc3_sources.py','    readers=[s, inst, trace, binding','    readers=[s, trace, binding')
span("gc3_sources.py",'    if rebuilt:\n','    check(src["sun_channels"]', '''    if rebuilt:
        # The original installed object is immutable. A frame-local commit must
        # bind the new Trace to this particular scene and every current reader.
        commit=src["trace_commit"]
        check(positive(initial["generation"]) and trace["generation"]>initial["generation"]
              and positive(commit["install_serial"]) and commit["install_serial"]==inst["serial"]
              and commit["trace"]==trace and commit["world"]==s["world"]
              and commit["content"]==inst["content"] and commit["resources"]==inst["resources"],
              "unbound local Trace rebuild")
        if "trace_generation" in inst:
            check(positive(inst["trace_generation"]) and inst["trace_generation"]==initial["generation"],
                  "stale installation record")
    else:
        check("trace_commit" not in src,"unexpected alternate Trace")
        commit=inst
    readers.append(commit)
    if rebuilt or any("scene_snapshot_id" in r for r in readers):
        token=s.get("scene_snapshot_id")
        check(isinstance(token,str) and token.strip() and all(r.get("scene_snapshot_id")==token for r in readers)
              and positive(commit.get("trace_generation")) and commit["trace_generation"]==trace["generation"],
              "unbound or stale scene/Trace snapshot")
    elif "trace_generation" in inst:
        check(positive(inst["trace_generation"]) and inst["trace_generation"]==trace["generation"],
              "stale installed Trace")
''')
