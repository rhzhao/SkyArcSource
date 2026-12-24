"""Portable interval audit. No project code or original analysis module is imported."""
if not __debug__:
    raise SystemExit("Optimized Python (-O or -OO) is refused.")
import csv
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
FAC = "facade_fs (1)"
BASE = "land_fs (38)"
VIEW = "Survey and flight"
WINDOWS = {"old": ("7.37", "9.60"), "east": ("16.30", "17.30")}
CUT = 1_000_000
INPUTS = {
    "events": "jobs/B1/trace/rows/intervals.csv",
    "registered": "jobs/B1/trace/rows/shader-list.csv",
    "compare": "jobs/B1/trace/results/samples.csv",
    "parts": "analysis/metal/join2/parts.csv",
    "run": "runs/10-trace/data/nora.csv",
    "flight": "runs/10-trace/data/flight.csv",
    "route": "runs/10-trace/data/route218.csv",
}


class Rejected(Exception):
    pass


def check(value, message):
    if not value:
        raise Rejected(message)


def read_csv(data):
    return csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""))


def table(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def classify(t):
    for label, (lo, hi) in WINDOWS.items():
        if Decimal(lo) <= Decimal(t) < Decimal(hi):
            return label
    return None


def source_tables():
    """Replay the pinned target-only extraction, independently of the old assignments."""
    d = HERE.parents[2]
    check(HERE == d / "jobs/B1/trace2", "Full replay requires a local project checkout.")
    pins = {}
    for line in (HERE / "sources.sha256").read_text().splitlines():
        sha, key = line.split("  ", 1)
        check(key in INPUTS.values() and key not in pins, "Unexpected source path.")
        pins[key] = sha
    check(set(pins) == set(INPUTS.values()), "Incomplete source list.")

    def source(which):
        key = INPUTS[which]
        p = d / key
        check(p.resolve() == p, "Source path changed.")
        data = p.read_bytes()
        check(digest(data) == pins[key], "Source digest changed.")
        return read_csv(data)

    frames = {}
    flights = list(source("flight"))
    runs = list(source("run"))
    routes = list(source("route"))
    check(len(flights) == len(runs) == len(routes) == 962, "Flight rows changed.")
    for i, (f, r, u) in enumerate(zip(flights, runs, routes), 1):
        check(r["serial"] == u["serial"] == str(i) and f["t"] == r["t"] and
              r["aircraft"] == "Arc07" and u["arm"] == u["actual"] == "F" and
              f["period"] == "0" and f["quality"] == f["rt"] == f["fx"] == "1" and
              r["uploads"] == u["uploads"], "Flight identity changed.")
        frames[i] = (f["t"], r["uploads"], u["face_draws"], u["face_tris"])

    registry = defaultdict(set)
    counts = Counter()
    for r in source("registered"):
        registry[r["shader-type"], r["name"]].add((r["pc-start"], r["pc-end"]))
        counts[r["shader-type"]] += 1
    spans = defaultdict(list)
    for r in source("parts"):
        i = int(r["serial"])
        check(i == int(r["frame"]) + 22 and Decimal(frames[i][0]) == Decimal(r["t"]),
              "Clock alignment changed.")
        a, b = int(r["lo"]), int(r["hi"])
        check(0 <= a < b, "Invalid part.")
        spans[r["channel"]].append((a, b, i, r["stage"], r["eligible"]))
    events = defaultdict(list)
    for line, r in enumerate(source("events"), 2):
        c, label = r["shader-type"], r["name"]
        check(c == r["channel-name"] and (c, label) in registry and
              r["event-name"] == "Shader Timeline", "Invalid event.")
        start, duration = int(r["start"]), int(r["duration"])
        check(duration > 0, "Invalid duration.")
        events[c].append((start, start + duration, label, Decimal(r["percent-of-kick"]), line))
    keys, views, solar = Counter(), Counter(), Counter()
    observations, assigned, unique = [], {}, set()
    for channel, stream in sorted(events.items()):
        candidates = iter(sorted(spans[channel]))
        part = next(candidates, None)
        active = []
        for start, end, label, percentage, line in sorted(stream):
            while part and part[0] <= start:
                active.append(part)
                part = next(candidates, None)
            active = [p for p in active if p[1] > start]
            hits = [p for p in active if end <= p[1]]
            check(len(hits) == 1, "Missing or ambiguous enclosing part.")
            a, b, i, stage, eligible = hits[0]
            check((end - start) * 10**11 // (b - a) == percentage * 10**9,
                  "Single-part denominator failed.")
            k = (channel, a, b, label)
            check(k not in unique, "Repeated label inside one part.")
            unique.add(k)
            keys[channel, label] += 1
            assigned[line] = (i, stage, channel, label, a, b, start, end)
            if channel != "Fragment":
                continue
            if stage == "Articulated aircraft sunlight":
                solar[label] += 1
            if stage in (VIEW, "Planar reflection"):
                views[stage] += 1
            t, uploads, draws, tris = frames[i]
            window = classify(t)
            if stage == VIEW and window:
                check(eligible == "True", "Excluded main part.")
                observations.append(dict(window=window, serial=i, t=t, uploads=uploads,
                    facade_draws=draws, facade_tris=tris, part_ns=b-a,
                    label=label, start_in_part_ns=start-a, end_in_part_ns=end-a))

    # Only now read the old join. It does not determine any assignment or window.
    n = len(assigned)
    for r in source("compare"):
        old = (int(r["serial"]), r["stage"], r["channel"], r["shader"],
               int(r["part_lo_ns"]), int(r["part_hi_ns"]), int(r["start_ns"]), int(r["end_ns"]))
        check(assigned.pop(int(r["csv_line"]), None) == old, "Prior attribution differs.")
    check(not assigned, "Missing comparison rows.")
    multiple = [k for k in keys if len(registry[k]) > 1]
    scope = dict(bound_rows=n, rows_by_stage={c:len(v) for c,v in events.items()},
                 registered_rows=counts, observed_label_stage_keys=len(keys),
                 multi_pc_keys=len(multiple), rows_with_multi_pc=sum(keys[k] for k in multiple),
                 fragment_rows_by_view=views, sunlight_fragment_labels=solar,
                 old_join_disagreements=0, at_most_one_row_per_label_per_part=True)
    return {"main.csv": table(observations),
            "scope.json": (json.dumps(scope, indent=2, sort_keys=True) + "\n").encode()}


def union(intervals):
    """Count labelled time once, even for nested intervals."""
    points = Counter()
    for a, b in intervals:
        check(0 <= a < b, "Invalid interval.")
        points[a] += 1
        points[b] -= 1
    total = active = previous = 0
    for x, change in sorted(points.items()):
        if active:
            total += x - previous
        active += change
        previous = x
    check(active == 0, "Unbalanced boundaries.")
    return total


def relations(span, others):
    a, b = span
    inside, partial = [], []
    for name, (lo, hi) in sorted(others.items()):
        if a <= lo and hi <= b:
            inside.append(name)
        elif max(a, lo) < min(b, hi):
            partial.append(name)
    return inside, partial


def percent(ratio):
    return f"{Decimal(100 * ratio.numerator) / Decimal(ratio.denominator):.5f}"


def analyze(raw):
    parsed = list(read_csv(raw))
    groups = defaultdict(list)
    details = []
    annotated = {}
    covered = Counter()
    lengths = Counter()
    early = Counter()
    early_hit = Counter()
    for i, rows in groupby(parsed, lambda r: int(r["serial"])):
        items = list(rows)
        meta = {(r["window"], r["t"], r["uploads"], r["facade_draws"],
                 r["facade_tris"], int(r["part_ns"])) for r in items}
        check(len(meta) == 1 and i not in annotated, "Mixed frame identity.")
        w, t, up, draws, tris, d = meta.pop()
        check(classify(t) == w and w in WINDOWS, "Window mismatch.")
        spans = {r["label"]: (int(r["start_in_part_ns"]), int(r["end_in_part_ns"])) for r in items}
        check(len(spans) == len(items) and {FAC, BASE} <= set(spans) and
              all(0 <= a < b <= d for a,b in spans.values()), "Bad labels or endpoints.")
        annotated[i] = (w, up, draws, tris, d, spans)
        covered[w] += union(spans.values())
        lengths[w] += d
        # Work in tenths of a nanosecond so the 70% clip never rounds a boundary.
        head = union((10*x, min(10*y, 7*d)) for x,y in spans.values() if 10*x < 7*d)
        early[w] += head
        early_hit[w] += bool(head)
        for name in (FAC, BASE):
            a, b = spans[name]
            other = {k:v for k,v in spans.items() if k != name}
            inside, partial = relations((a, b), other)
            hits = sum(a <= x and y <= b for x,y in other.values())
            crossings = sum(min(b,y) > max(a,x) for x,y in other.values())
            check(hits == len(inside) and crossings == len(inside) + len(partial), "Overlap check failed.")
            long = b - a >= CUT
            start = Fraction(a,d)
            end = Fraction(b,d)
            last = b == max(y for x,y in spans.values())
            groups[w,name,long].append((i,start,end,hits,crossings,last))
            details.append(dict(window=w, serial=i, label=name, span_ns=b-a, ge_1ms=int(long),
                start_position_pct=percent(start), end_position_pct=percent(end), tail_gap_ns=d-b,
                latest_end_including_ties=int(last), contained=hits, partial=len(partial),
                contained_labels="|".join(inside), partial_labels="|".join(partial)))
    expected = set(range(350,424)) | set(range(690,742))
    check(set(annotated) == expected and len(parsed) == 1040, "Window incomplete.")
    check(annotated[399][1:4] == annotated[401][1:4] == ("0", "35", "6323860"),
          "The matched submission example changed.")
    result = []
    for (w,name,long), values in sorted(groups.items()):
        serial, begin, end, nested, overlap, latest = zip(*values)
        result.append(dict(window=w, label=name, ge_1ms=int(long), rows=len(values),
            first=min(serial), last=max(serial),
            start_min_pct=percent(min(begin)), start_median_pct=percent(median(begin)),
            start_max_pct=percent(max(begin)), end_min_pct=percent(min(end)),
            end_median_pct=percent(median(end)), end_max_pct=percent(max(end)),
            any_overlap_rows=sum(n > 0 for n in overlap),
            any_contained_rows=sum(n > 0 for n in nested),
            nested_min=min(nested), nested_max=max(nested),
            latest_end_including_ties=sum(latest),
            overlaps_without_containment="|".join(str(i) for i,x,y in zip(serial,nested,overlap) if not x and y)))
    total = [dict(window=w, serials=sum(row[0]==w for row in annotated.values()),
                  fragment_part_ns=lengths[w], labelled_union_ns=covered[w],
                  labelled_span_coverage_pct=percent(Fraction(covered[w],lengths[w])),
                  first_70pct_frames_with_label=early_hit[w],
                  first_70pct_span_coverage_pct=percent(Fraction(early[w],7*lengths[w]))) for w in WINDOWS]
    return {"details.csv":table(details), "groups.csv":table(result), "coverage.csv":table(total)}


def verify_manifest():
    prefix = "jobs/B1/trace2/"
    expected = {"main.csv", "scope.json", "details.csv", "groups.csv", "coverage.csv",
                "report.md", "recheck.py", "sources.sha256", "tests.csv"}
    for line in (HERE / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        check(name.startswith(prefix) and name[len(prefix):] in expected, "Unexpected manifest entry.")
        key = name[len(prefix):]
        expected.remove(key)
        path = HERE / key
        check(path.resolve() == path and digest(path.read_bytes()) == sha, "Package digest changed.")
    check(not expected, "Incomplete manifest.")


def main(args):
    check(args in ([], ["--source"]), "Use the default mode or --source.")
    verify_manifest()
    if args:
        archive = source_tables()
        for key, value in archive.items():
            check(value == (HERE / key).read_bytes(), "Archived input differs.")
    raw = (HERE / "main.csv").read_bytes()
    for key, value in analyze(raw).items():
        check(value == (HERE / key).read_bytes(), "Computed output differs.")
    print("OK", "archive and package" if args else "package", "126 frames / 1040 labels / 252 intervals")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Rejected as error:
        raise SystemExit(str(error))
    except Exception:
        raise SystemExit("Input unavailable or malformed.") from None
