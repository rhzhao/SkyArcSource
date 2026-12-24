"""FX15 tests. Synthetic measurements stay in memory and never enter the score."""
import json
import unittest

import score as s


def fake(pair, direction, i, saving=1.0, bias=.1, skip=False, heat=0, base=12):
    """An artificial fixed pose, with a fixed right-arm penalty."""
    rows = []
    meta = dict(q=2, run=f"{pair}-{direction}-{i}", pair=pair, direction=direction,
                spec="fixture:time:2:23:test")
    for rep in range(4):
        for slot, arm in enumerate(s.ORDERS[rep % 2]):
            test = (arm == "B") != (direction == "R")
            gpu = base + bias*(arm == "B") - (saving if test and pair not in s.NULLS else 0)
            for _ in range(8):
                rows.append(dict(heat=heat, gpu=gpu, cpu=.2 + .15*test, arm=arm, rep=rep,
                                 slot=slot, serial=len(rows)+1, skip=int(skip and (test or pair=="BB"))))
    return meta, {23: rows}


def cohort(n=2, skip=False, saving=1, base=12):
    return [fake(pair, d, i, saving=saving, skip=skip and pair != "AA", base=base)
            for pair, d in [("AA", "N"), ("BB", "N"), ("B", "F"), ("B", "R")] for i in range(n)]


def result(runs):
    blocks, procs, _ = s.analyze(runs)
    return next(x for x in s.summarize(blocks, procs)[1] if
                (x["q"], x["id"], x["pair"], x["heat"]) == (2, "23", "B", "0"))


class ScoreTests(unittest.TestCase):
    def test_pair_dictionary(self):
        for pair, names in s.REQUESTS.items():
            for i, name in enumerate(names):
                left, right, p, d = s.decode(name)
                self.assertEqual(p, pair)
                self.assertEqual(d, "N" if p in s.NULLS else ("F", "R")[i])
        self.assertEqual(s.decode("BB")[2:], ("B", "F"))
        self.assertEqual(s.decode("CheckedXvsXAA")[2:], ("B", "R"))
        with self.assertRaises(ValueError):
            s.decode("BBXvsXMixMA")

    def test_pose_keys(self):
        for q in (1, 2):
            for dusk, day in zip(s.IDS[:6], s.IDS[6:]):
                d, a = s.key_info(q, dusk), s.key_info(q, day)
                self.assertEqual((d["day_id"], d["ms"], d["leg0"]), (a["id"], a["ms"], day-1))
                self.assertEqual((a["dusk_id"], a["pixels"]), (d["id"], d["width"]*d["height"]))
                self.assertNotEqual(d["period"], a["period"])
        self.assertEqual(s.key_info(1, 6)["lib"], "daylight")
        self.assertEqual(s.key_info(1, 20)["lib"], "clear_dusk")
        self.assertEqual(s.key_info(2, 20)["lib"], "hardware")

    def test_sign_and_bias(self):
        runs = cohort()
        # Imbalance of independent process counts must not weight the two arms.
        runs.append(fake("B", "F", 2))
        r = result(runs)
        self.assertEqual((r["F_n_proc"], r["R_n_proc"]), (3, 2))
        for k, val in dict(F_gain=.9, R_gain=1.1, gain=1., half_F_minus_R=-.1,
                           null_lr=-.1, residual_bias=0., cpu_cost=.15, p99_cost=-1.).items():
            self.assertAlmostEqual(r[k], val)
        self.assertEqual((r["status"], r["quality_status"]), ("timing_signal_only", "unverified"))
        self.assertEqual(s.analyze([runs[-2]])[0][0]["logical_order"], "BAAB")

    def test_no_pseudoreplication(self):
        r = result(cohort(1))
        self.assertEqual((r["F_n_proc"], r["F_n_dual_blocks"], r["status"]), (1, 4, "hold"))
        self.assertIn("AA_need_processes", r["issues"])
        r = result(cohort()[:-2])
        self.assertIsNone(r["gain"])
        self.assertEqual(r["R_n_proc"], 0)

    def test_missing_order_cannot_be_pooled(self):
        runs = cohort()
        for i in range(2):
            for row in runs[4+i][1][23]:
                row["heat"] = (row["rep"]+i) % 2
        r = result(runs)
        self.assertEqual(r["F_n_proc"], 0)
        self.assertIsNone(r["F_gain"])

    def test_heat_drift_and_mixed_skip(self):
        run = fake("B", "F", 0, base=10)
        rows = run[1][23]
        rows[1]["heat"] = 1
        for x in rows[40:48]:
            x["gpu"] = 11
        rows[72]["skip"] = 1
        b, p, profile = s.analyze([run])
        self.assertEqual([x["reason"] for x in b], ["heat_change", "drift", "mixed_skip", ""])
        self.assertEqual((p[0]["n_blocks"], p[0]["dual"]), (1, 0))
        self.assertEqual(sum(r["n"] for r in profile if r["scope"] == "valid"), 32)
        self.assertEqual(sum(r["n"] for r in profile if r["scope"] == "all"), 128)

    def test_a_single_unpaired_aa_outlier_still_sets_floor(self):
        runs = cohort()
        noisy = fake("AA", "N", 2, bias=1.7)
        for x in noisy[1][23][32:]:
            x["heat"] = 1
        r = result(runs+[noisy])
        self.assertEqual(r["AA_n_proc"], 2)
        self.assertAlmostEqual(r["AA_max_abs_block"], 1.7)
        self.assertAlmostEqual(r["floor"], 1.7)
        self.assertEqual(r["status"], "hold")

    def test_relative_floor_and_strict_inequality(self):
        r = result(cohort(base=40, saving=1))
        self.assertGreaterEqual(r["floor"], 1.2)
        self.assertIn("F_below_floor", r["issues"])
        r = result(cohort(saving=.6))
        self.assertEqual(r["F_over_floor"], 0)
        self.assertEqual(r["status"], "hold")

    def test_same_order_cross_process_drift(self):
        runs = cohort()
        runs[4] = fake("B", "F", 0, base=14)
        r = result(runs)
        self.assertGreater(r["F_same_order_drift_pct"], 10)
        self.assertIn("F_same_order_drift", r["issues"])

    def test_mirror_never_promoted(self):
        r = result(cohort(skip=True, saving=3))
        self.assertAlmostEqual(r["gain"], 3)
        self.assertEqual((r["skip"], r["bb_skip"], r["status"]), ("01", "11", "mirror_hold"))
        self.assertEqual((r["R_ref_skip"], r["R_test_skip"], r["R_n_arm"]), (0, 128, 128))

    def test_process_median_not_pooled_reps(self):
        runs = cohort()
        runs[4] = fake("B", "F", 0, saving=1.2)
        for row in runs[4][1][23][64:]:
            row["heat"] = 1
        r = result(runs)
        self.assertAlmostEqual(r["F_gain"], 1.0)
        self.assertEqual(r["F_n_dual_blocks"], 6)

    def test_reject_duplicates_and_overlaps(self):
        def window(name, start, end, digest):
            return dict(run=name, started=start, finished=end, raw_sha256=digest, reason=""), {}
        runs = [window("a", 1, 2, "a"), window("b", 2, 3, "a"), window("c", 3, 8, "c"),
                window("d", 4, 5, "d"), window("e", 7, 9, "e"), window("f", 9, 10, "f")]
        self.assertEqual([m["run"] for m, _ in s.independent(runs)], ["a", "f"])
        self.assertEqual(runs[1][0]["reason"], "duplicate_raw")

    def test_type7_and_no_data(self):
        self.assertAlmostEqual(s.quantile(range(1, 65), .99), 63.37)
        self.assertEqual(result([])["status"], "no_data")

    def test_input_fail_closed(self):
        path = s.ROOT / "Checked-time-2-clean"
        self.assertTrue((path / "ok").is_file())
        blobs = {k: (path / k).read_bytes() for k in ("ok", "inputs.json", "raw.csv", "log")}
        verified = s.validate(path.name, blobs, {})
        self.assertEqual(len(verified[23]), 128)
        for k, v in (("binary", "other"), ("aircraft", "Arc49"), ("right_sea", 0),
                     ("control", {}), ("sources", {}), ("base", "BB")):
            m = dict(json.loads(blobs["inputs.json"]), **{k: v})
            with self.assertRaises(ValueError):
                s.validate(path.name, {**blobs, "inputs.json": json.dumps(m).encode()}, {})
        for k, a, b in (("log", b"2853x2007", b"1536x1081"), ("log", b"skip=false", b"skip=true"),
                        ("raw.csv", b"27,2500", b"27,2501"), ("raw.csv", b",false,", b",true,"),
                        ("raw.csv", b",A,3,1,", b",A,3,2,")):
            with self.assertRaises(ValueError):
                s.validate(path.name, {**blobs, k: blobs[k].replace(a, b, 1)}, {})

    def test_all_arm_manifests_and_both_pixel_inputs(self):
        # Exercise the real parser with in-memory permutations of a stock manifest.
        path = s.ROOT / "Checked-time-2-clean"
        self.assertTrue((path / "ok").is_file())
        source = json.loads((path / "inputs.json").read_bytes())
        shaders = {s.AA: source["control"], s.M03: source["sources"]}
        for q in (1, 2):
            for pair, names in s.REQUESTS.items():
                for variant in names:
                    left, right, _, ori = s.decode(variant)
                    l, a = s.ARMS[left]
                    r, b = s.ARMS["BB" if right == "Checked" else right]
                    w, h = s.PIXELS[q]
                    m = dict(source, spec=f"{variant}:time:{q}:6,20:new:1", base=left,
                             left_sea=a, right_sea=b, control=shaders[l], sources=shaders[r])
                    log = ["SkyArc A1 Metal hardware RT", f"211 Apple M5 Pro {w}x{h} init=1s"]
                    raw = [s.HEADER]
                    for ident in (6, 20):
                        lib = s.key_info(q, ident)["lib"]
                        if left != "AA":
                            log.append(f"211 reference override {lib}")
                        log.append(f"211 loaded {lib} 1s")
                        for rep in range(4):
                            for slot, arm in enumerate(s.ORDERS[rep%2]):
                                sea = a if arm == "A" else b
                                if sea:
                                    log.append(f"SEA {ident:02} 2000 {arm} {slot} skip=false")
                                gpu = 12 if (arm == "A") != (ori == "R") else 11
                                for index in range(3, 11):
                                    raw.append(f"{ident:02},2000,0,0,{lib},{q},{rep},{slot},{arm},"
                                               f"{index},{len(raw)},0,{gpu},0.1,1,false,{sea},0")
                        log.append(f"211 {ident:02} serial={len(raw)-1} 1s")
                    log.append("test result: ok. 1 passed; 0 failed")
                    audit = {"run": f"{variant}-time-{q}-new-1"}
                    data = {"ok": b"2000000000", "inputs.json": json.dumps(m).encode(),
                            "log": "\n".join(log).encode(), "raw.csv": "\n".join(raw).encode()}
                    selected = s.validate(audit["run"], data, audit)
                    blocks, procs, _ = s.analyze([(audit, selected)])
                    self.assertEqual([p["id"] for p in procs], ["06", "20"])
                    self.assertEqual([p["spec_id"] for p in procs], ["6", "20"])
                    self.assertTrue(all(p["gain"] == 1 and p["dual"] for p in procs))

    def test_bad_sign_and_swap_drift(self):
        runs = cohort()
        for row in runs[4][1][23][:32]:
            if row["arm"] == "B":
                row["gpu"] = 13
        self.assertIn("F_inconsistent_sign", result(runs)["issues"])
        runs = cohort()
        for i in range(2):
            runs[-1-i] = fake("B", "R", i, base=14)
        self.assertIn("swap_same_order_drift", result(runs)["issues"])

    def test_requested_counts_match_missing_cells(self):
        blocks, procs, _ = s.analyze(cohort())
        gaps = s.summarize(blocks, procs)[2]
        plan = s.requests(gaps)
        for g in gaps:
            n = sum(x["q"] == g["q"] and x["target_heat"] == g["heat"] and
                    x["spec_name"] == g["spec_name"] and g["id"] in x["ids"].split(",") for x in plan)
            self.assertEqual(n, g["need_at_least"])

    def test_output_refusals(self):
        with self.assertRaises(FileExistsError):
            s.output_directory("tmp")
        for path in ("../other", "/tmp/out", "a/b", ".", ".."):
            with self.assertRaises(ValueError):
                s.output_directory(path)


if __name__ == "__main__":
    unittest.main()
