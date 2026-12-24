from pathlib import Path
p=Path('group_gate.py')
s=p.read_text().replace('def decide(requested, expected, observed,','def _inspect(requested, expected, observed,')
i=s.index("    # Source receipts alone")
j=s.index("    if not same(FROZEN",i)
s=s[:i]+'''    # A1 fallback night alongside candidate hardware is never an eligible night run.
    if variant in ("entry","fog") and type(plan) is dict and plan.get("period")==3:
        failures.append("night_lock")
''' +s[j:]
s=s.replace('or not same(dict.fromkeys(SCENE,scene_epoch),observed.get("snapshot"))','or not same(dict.fromkeys(SCENE,scene_epoch),observed.get("snapshot_versions"))')
s=s[:s.index('    return {"requested": requested')]+'    return failures\n'
p.write_text(s)
