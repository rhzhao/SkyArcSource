"""Independent recheck of A1's empty-page labels. The host sets a pipeline for
all 22 facade pages each frame, drawn or not (scene.rs:1769-1771)."""
import csv
from collections import defaultdict
from pathlib import Path
H = Path(__file__).resolve().parent; J = H.parent.parent; D1 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1")
R = lambda p: list(csv.DictReader(open(p)))
ch = lambda t: sum(a != b for a, b in zip(t, t[1:]))
tiles = R(J / "A1/tiles.csv"); pg = R(J / "A1/pages.csv"); P = [int(p["page"]) for p in pg]
style = defaultdict(set)
for t in tiles:
    for k in "OMSFU":
        if int(t[k]): style[int(t["page"])].add(k)
a1 = {p: next(iter(style[p])) if len(style[p]) == 1 and style[p] <= {"O", "M"} else "F" for p in P}
b2 = {p: "F" if any(int(t["n31"]) for t in tiles if int(t["page"]) == p) else "N01" for p in P}
used = defaultdict(list)
for r in R(D1 / "parent.csv"): used[int(r["serial"])].append(int(r["page"]))
pose = {int(r[0]): (float(r[1]), int(float(r[2]))) for r in csv.reader(open(D1 / "poses.csv"))}
win = dict(all690=lambda t, s: True, route=lambda t, s: t >= 0 and not s, old=lambda t, s: 7.37 <= t < 9.6 and not s, east=lambda t, s: 16.3 <= t < 17.3 and not s, low=lambda t, s: 18.5 <= t < 19.5 and not s)
out = []
# Two-change budget: keep the heaviest single run of labelled pages (here 13-17, page 5 drops to F).
runs, tri = [], {int(p["page"]): int(p["triangles"]) for p in pg}
for p in P:
    if a1[p] != "F": runs[-1].append(p) if runs and runs[-1][-1] == p - 1 else runs.append([p])
keep = max(runs, key=lambda r: sum(tri[p] for p in r)); fit = {p: a1[p] if p in keep else "F" for p in P}
for arm, lab in (("A1", fit), ("A1_unbudgeted", a1), ("B2", b2)):
    for w, f in win.items():
        s = [k for k, v in pose.items() if f(*v)]
        drawn = [ch([lab[p] for p in used[k]]) for k in s]; fixed = ch([lab[p] for p in P])
        blank = [ch([lab[p] if p in used[k] else "F" for p in P]) for k in s]
        skip = [ch([lab[p] for p in P if p in used[k]]) for k in s]
        out.append([arm, w, len(s), sum(not used[k] for k in s), max(drawn), sum(drawn), fixed, fixed * len(s), max(blank), sum(b > 2 for b in blank), sum(skip)])
head = "arm window frames empty_frames drawn_changes_max drawn_changes fixed_label_changes_per_frame fixed_label_changes blank_as_F_max blank_as_F_over_2 skip_empty_pages_changes".split()
with open(H / "empty.csv", "w", newline="") as f: csv.writer(f, lineterminator="\n").writerows([head, *out])
no_name = [p for p in P if style[p] == {"U"}]
print("dropped by budget", [p for p in P if a1[p] != fit[p]]); print("pages with no registered object", no_name)
assert a1 == {int(p["page"]): p["hint"] for p in pg}
for r in out: print(*r)
if (J / "A1/p1_windows.csv").exists():
    x = {(r["arm"], r["window"]): r for r in R(J / "A1/p1_windows.csv")}
    for r in out:
        if r[0] == "A1_unbudgeted": continue
        y = x[r[0], r[1]]; assert (r[5], r[7], r[8], r[9]) == tuple(int(y[k]) for k in ("predicted_draw_changes", "predicted_setter_changes", "empty_F_peak", "empty_F_exceeded")), (r, y)
    print("matches A1 p1_windows")
