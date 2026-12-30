"""Native tail controls. All values are synthetic and provide no performance evidence."""
import unittest

import diagnose
from cases import FIELDS, analyze, csv_bytes, make
from experiments import AL7, AS1
from test_phase import events


def trial(rows, model, *more):
    return analyze(csv_bytes(rows, [*FIELDS, *model._fields, "use_rate", *more]), arc07=True)


def profile(n=12):
    rows = make([16.667]*n)
    for i, r in enumerate(rows):
        r.update(clear_pair=1, input_source=3, clock=4, camera_fix=1, use_rate=int(i > 0))
    return rows


def slot_rows(mode=3):
    rows = profile()
    gate = mode in (1,3)
    for i, r in enumerate(rows):
        r.update(slot_mode=mode, slot_tick_ms=8.33333333 if gate else 16.66666667,
                 slot_callbacks=1+i*(1+int(gate)), slot_skipped=i*int(gate),
                 slot_hold_ms=16.16666667 if mode in (2,3) else 0, replaced=0, stale=0)
    return rows


def leaves(arm=4):
    rows = profile()
    leaf, strips = arm in (2,4), arm in (3,4)
    for r in rows:
        r.update(dict.fromkeys(AL7._fields, 0))
        r.update(town_eligible=1, town_library=2, town_owners=3, town_twin=int(leaf),
                 town_mixed=int(leaf), town_pure=int(leaf), ls_arm=arm, ls_valid=1,
                 ls_primary=1, ls_crowns=int(leaf), ls_pre=100*int(leaf), ls_shaded=100,
                 ls_mask_tiles=4*int(leaf), ls_shade_tiles=4, ls_same=1, ls_mixed_draw=int(leaf),
                 ls_publication=21, ls_cx=-54120, ls_pages=30, ls_path=1, ls_ready=int(strips))
    return rows


def retry(rows, i):
    r = rows[i]
    r.update(event="no_drawable", submission=0, live=0)
    for other in rows[i+1:]:
        other["submission"] -= 1
    return r


class Slots(unittest.TestCase):
    def test_link_min_both_are_distinct_and_hold_is_a_request(self):
        for mode,name in enumerate(("link","min","both"),1):
            for source in (2,3):
                rows = slot_rows(mode)
                for r in rows:
                    r["input_source"] = source
                report = trial(rows,AS1)
                self.assertEqual(report["status"],"ok")
                run, = report["runs"]
                self.assertEqual(run["experiment"],"AS1/"+name)
                self.assertEqual(run["slot_hold_request_n"],13 if mode & 2 else 0)
                self.assertEqual(run["slot_skipped_delta"],12 if mode & 1 else 0)
                self.assertEqual(run["experiment_pairs_n"],12)
                self.assertAlmostEqual(run["slot_tick_p50_ms"],8.333 if mode & 1 else 16.667,places=3)
                self.assertAlmostEqual(run["p50_ms"],16.667,places=3)
                self.assertIn("AS1/"+name, diagnose.markdown(report,0))

    def test_incompatible_units_counts_sources_and_unknowns_cannot_label_active_arm(self):
        for edit in (dict(slot_hold_ms=.01616666), dict(slot_hold_ms=0), dict(slot_tick_ms=.008333),
                     dict(slot_tick_ms=8333333), dict(slot_tick_ms="NaN"), dict(slot_callbacks=-1),
                     dict(slot_mode="1.0"), dict(slot_skipped=200), dict(slot_mode=4), dict(input_source=4),
                     dict(route=10), dict(period=1), dict(clock=0), dict(use_rate="x"), dict(stale=""),
                     dict(input_source="03")):
            rows = slot_rows()
            rows[5].update(edit)
            with self.subTest(edit=edit):
                report = trial(rows,AS1)
                self.assertEqual(report["status"],"partial")
                self.assertEqual(report["audit"]["invalid_rows"],0)
                self.assertEqual(len(events(report,"experiment_issue")),1)
                self.assertEqual([r["experiment"] for r in report["runs"]],
                                 ["AS1/both","AS1/unknown","AS1/both"])
                self.assertNotIn("slot_tick_p50_ms",report["runs"][1])

    def test_bad_ticket_order_and_singletons_do_not_claim_an_interval(self):
        rows = slot_rows()
        rows[3]["callback_s"] = rows[3]["begin_s"] + .001
        report = trial(rows, AS1)
        self.assertIn("slot_link",report["audit"]["experiment_issues"])
        for model, samples, field in ((AS1,slot_rows(),"slot_skipped_delta"),
                                      (AL7,leaves(),"ls_drop_delta")):
            run, = trial(samples[:1],model)["runs"]
            self.assertEqual(run["experiment_pairs_n"], 0)
            self.assertIsNone(run[field])

    def test_skipped_replaced_and_stale_require_full_accounting_even_on_retry(self):
        rows = slot_rows()
        retry(rows,4)["slot_hold_ms"] = 0
        for row in rows[4:]:
            row.update(replaced=1, stale=1, slot_callbacks=row["slot_callbacks"]+2)
        report = trial(rows,AS1)
        self.assertEqual(report["status"],"ok")
        self.assertEqual(report["audit"]["bridges"],1)
        self.assertEqual(report["runs"][0]["experiment_pairs_n"],10)
        self.assertEqual(report["runs"][0]["slot_skipped_delta"],10)
        rows[4]["slot_callbacks"] += 1
        report = trial(rows,AS1)
        self.assertEqual(report["audit"]["experiment_issues"]["slot_accounting"],1)
        self.assertEqual(report["audit"]["bridges"],0)
        self.assertEqual(report["status"],"partial")

    def test_timer_does_not_inherit_slot_or_skip_history(self):
        rows = slot_rows()
        rows[4].update(dict.fromkeys(AS1._fields, 0))
        rows[4].update(target_s=0, callback_s=0, use_rate=0)
        report = trial(rows,AS1)
        self.assertEqual([r["experiment"] for r in report["runs"]], ["AS1/both","AS1/timer","AS1/both"])
        self.assertEqual(report["status"],"ok")
        rows[4]["slot_hold_ms"]=16.16666667
        self.assertIn("slot_timer", trial(rows,AS1)["audit"]["experiment_issues"])

    def test_alternating_modes_cut_without_downranking_core_receipts(self):
        rows = slot_rows(1)[:6] + slot_rows(2)[6:]
        report = trial(rows,AS1)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["audit"]["intervals"], 11)
        self.assertEqual([r["experiment"] for r in report["runs"]], ["AS1/link","AS1/min"])


class LeafShadow(unittest.TestCase):
    def test_all_four_arms_and_only_supported_sources(self):
        for arm,name in enumerate(("A","L","S","LS"),1):
            for source,route,clock,camera in ((3,0,4,1),(3,0,0,0),(1,10,0,0)):
                rows = leaves(arm)
                for row in rows:
                    row.update(input_source=source, route=route, clock=clock, camera_fix=camera)
                report = trial(rows,AL7)
                self.assertEqual(report["status"],"ok")
                run, = report["runs"]
                self.assertEqual((run["experiment"],run["ls_hit_n"]),("AL7/"+name,13))
                self.assertEqual(run["experiment_pairs_n"],12)
                for out in (diagnose.json_text(report),diagnose.markdown(report,1),diagnose.text_report(report,1)):
                    self.assertNotIn("-54120",out)
                    self.assertIn("AL7/"+name,out)

    def test_admitted_full_partial_resolve_hit_invalidation_and_reloading(self):
        rows = leaves()
        for i,row in enumerate(rows):
            row.update(ls_private=1, ls_publication=21+min(i,3)+int(i>=7),
                       ls_epoch=int(i>=7), ls_invalidated=int(i>=7), ls_dropped=int(i>=7))
        rows[1].update(ls_event=4, ls_path=3)
        rows[2].update(ls_event=4, ls_path=4, ls_reloaded=1)
        rows[3].update(ls_event=1, ls_path=5)
        rows[7].update(ls_event=4, ls_path=3)
        report = trial(rows,AL7)
        self.assertEqual(report["status"],"ok")
        run, = report["runs"]
        self.assertEqual((run["ls_full_n"],run["ls_partial_n"],run["ls_resolve_n"],run["ls_hit_n"]),(2,1,1,9))
        self.assertEqual((run["ls_reload_frames"],run["ls_invalidation_delta"],run["ls_drop_delta"]),(1,1,1))

    def test_mixed_generations_bad_flags_and_unsafe_reuse_are_not_certified(self):
        for edit in (dict(ls_valid=0), dict(town_owners=1), dict(ls_primary=0), dict(ls_same=0),
                     dict(ls_pre=80), dict(ls_mirror=1), dict(ls_mask_tiles=5), dict(ls_raw=1),
                     dict(ls_added=5), dict(ls_reloaded=1), dict(ls_ready=0), dict(ls_restore=1),
                     dict(ls_cx=-8), dict(ls_pages=2305), dict(ls_publication=0), dict(ls_path=2),
                     dict(ls_arm=9), dict(input_source=2), dict(input_source=4), dict(ls_light=1)):
            with self.subTest(edit=edit):
                rows = leaves()
                rows[5].update(edit)
                report = trial(rows,AL7)
                self.assertEqual(report["status"],"partial")
                self.assertEqual(report["audit"]["submitted"],13)
                issue, = events(report,"experiment_issue")
                self.assertEqual(issue["right"],6)
                self.assertEqual(report["runs"][1]["experiment"],"AL7/unknown")
                self.assertNotIn("ls_hit_n",report["runs"][1])

    def test_hits_cannot_switch_center_source_membership_or_publication(self):
        for edit,code in ((dict(ls_epoch=1),"ls_rebuild"), (dict(ls_invalidated=1),"ls_rebuild"),
                          (dict(ls_private=1),"ls_publication"), (dict(ls_cx=0),"ls_publication"),
                          (dict(ls_publication=22),"ls_publication"), (dict(ls_pages=31),"ls_publication")):
            with self.subTest(edit=edit):
                rows = leaves()
                for row in rows[6:]:
                    row.update(edit)
                report = trial(rows,AL7)
                self.assertEqual(report["status"],"partial")
                self.assertEqual(report["audit"]["experiment_issues"],{code:1})
                self.assertEqual([r["experiment_pairs_n"] for r in report["runs"]],[5,6])

    def test_no_publication_checks_across_rejected_attempt_or_segment_restart(self):
        for boundary in ("retry","segment"):
            rows = leaves()
            for row in rows[6:]:
                row.update(ls_publication=45, ls_epoch=1)
                if boundary == "segment":
                    row.update(segment=2)
            if boundary == "retry":
                retry(rows,5).update(dict.fromkeys(AL7._fields,0))
            report = trial(rows,AL7)
            self.assertEqual(report["status"],"ok")
            if boundary == "retry":
                self.assertEqual(report["audit"]["bridges"],1)
                self.assertEqual(report["runs"][0]["experiment_pairs_n"],10)
                rows[5]["ls_valid"]=1
                self.assertIn("ls_unsubmitted",trial(rows,AL7)["audit"]["experiment_issues"])


class Header(unittest.TestCase):
    def test_older_or_unrelated_extensions_remain_uninterpreted(self):
        for fields in (["unrelated_column"], ["aq_mode"], [k for k in AL7._fields if k.startswith("town_")]):
            report = analyze(csv_bytes(profile(), [*FIELDS, *fields, "use_rate"]))
            self.assertEqual(report["status"],"ok")
            self.assertNotIn("experiment", report["runs"][0])

    def test_partial_and_mixed_headers_preserve_clocks_without_claiming_an_arm(self):
        for options in (["slot_mode"], ["ls_arm"], [*AS1._fields, "town_eligible"],
                        [*AS1._fields,*AL7._fields], [*AL7._fields,"aq_mode"]):
            result = analyze(csv_bytes(profile(), [*FIELDS,*options,"use_rate"]))
            self.assertEqual((result["status"],result["audit"]["intervals"]), ("partial",12))
            self.assertEqual(result["audit"]["experiment_issues"],{"columns":13})
            self.assertTrue(result["runs"][0]["experiment"].endswith("/unknown"))
            self.assertIn("实验回执待核",diagnose.markdown(result,0))
