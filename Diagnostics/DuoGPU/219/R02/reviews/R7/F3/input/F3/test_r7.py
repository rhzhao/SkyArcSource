"""R7 CPU mutations. All evidence is synthetic; no MSL execution."""
from dataclasses import replace
from hashlib import sha256
import unittest
from unittest.mock import patch as mock

import numpy as np

import binding
import mirror
import patch
import payload
import probe
import witness as w
from test_payload import fixture,load_words,twins
from test_r6 import make_capture,memory,transcript


class R7(unittest.TestCase):
    def test_reported_dest_but_raw_data(self):
        arm = "late_rgb"
        with memory(arm) as (runs,pages,t):
            positive = make_capture(arm,runs,pages,t)
            keyed = make_capture(arm,runs,pages,t,keyed=True)
            for fault,col in (("first",8),("late",12)):
                # Both targeted pixels are twins. After the injection, swapping
                # just their captured values back simulates {page[raw],j}.
                def claim_only(words,mask):
                    words[0,[5,6],col:col+4] = words[0,[6,5],col:col+4]
                plain = make_capture(arm,runs,pages,t,fault)
                pretend = make_capture(arm,runs,pages,t,fault,mutate=claim_only)
                self.assertEqual(plain.data,pretend.data)
                args = ("21",7,arm,runs,pages,t,positive,pretend,fault,twins())
                logical = binding.verify_fault(*args)
                self.assertEqual(logical["logical_pixels"],2)
                self.assertEqual(logical["credited_pixels"],0)
                self.assertFalse(logical["address_proven"] or logical["control_verified"])
                bad = make_capture(arm,runs,pages,t,fault,keyed=True,mutate=claim_only)
                self.assertRaisesRegex(ValueError,"mirror wrong row",binding.verify_fault,
                                       *args,keyed_positive=keyed,keyed_control=bad)
                self.assertRaisesRegex(ValueError,"both keyed runs",binding.verify_fault,
                                       *args,keyed_control=bad)

    def test_outside_mask_wrong_pixel_torn(self):
        arm,fault = "late_rgb","late"
        with memory(arm) as (runs,pages,t):
            positive = make_capture(arm,runs,pages,t)
            control = make_capture(arm,runs,pages,t,fault)
            kp = make_capture(arm,runs,pages,t,keyed=True)
            args = ("21",7,arm,runs,pages,t,positive,control,fault,twins())
            for change in ("extra_water","wrong_pixel","torn","inactive","earlier","extra_invalid_w"):
                def alter(words,mask):
                    if change=="extra_water":
                        words[0,7,12:] = words[0,5,12:]
                    elif change=="wrong_pixel":
                        words[0,[5,7],12:] = words[0,[7,5],12:]
                    elif change=="torn":
                        words[0,6,12:14] ^= 1
                    elif change=="inactive":
                        words[0,0,8:12] = words[0,5,8:12]
                    elif change=="earlier":
                        words[0,5,8:12] = words[0,5,12:]
                    else:
                        words[0,1,8:12] = words[0,6,8:12]
                bad = make_capture(arm,runs,pages,t,fault,keyed=True,mutate=alter)
                # Regenerated file header, SHA and CRC pass, then the actual
                # data check must reject the specific additional fault.
                with self.subTest(change=change):
                    reason = {"inactive":"first payload","torn":"unknown|torn"}.get(change,"mirror wrong row")
                    self.assertRaisesRegex(ValueError,reason,binding.verify_fault,*args,
                                           keyed_positive=kp,keyed_control=bad)
            valid = make_capture(arm,runs,pages,t,fault,keyed=True)
            matched = binding.verify_fault(*args,keyed_positive=kp,keyed_control=valid)
            self.assertEqual(matched["mirror_column_changes"],{"first":0,"last":2})
            self.assertEqual(matched["credited_pixels"],2)
            self.assertFalse(matched["address_proven"] or matched["release_approved"])

    def test_keyed_run_and_stage_identity(self):
        arm,fault = "simd_coalesce","forced_share"
        with memory(arm) as (runs,pages,t):
            p = make_capture(arm,runs,pages,t)
            n = make_capture(arm,runs,pages,t,fault)
            kp = make_capture(arm,runs,pages,t,keyed=True)
            kn = make_capture(arm,runs,pages,t,fault,keyed=True)
            args = ("21",7,arm,runs,pages,t,p,n,fault,twins())
            self.assertRaisesRegex(ValueError,"reused mirror",binding.verify_fault,*args,
                                   keyed_positive=kp,keyed_control=kp)
            self.assertRaisesRegex(ValueError,"wrong value run",binding.verify_fault,*args,
                                   keyed_positive=kn,keyed_control=kp)
            self.assertRaisesRegex(ValueError,"header",binding.verify_fault,*args,keyed_positive=kp,
                                   keyed_control=replace(kn,data=kn.data.replace(b"F3VALv2",b"F3VALv1",1)))
            def mislabeled(words,mask):
                words[0,6,0] ^= (13^4)<<8
            bad = make_capture(arm,runs,pages,t,fault,keyed=True,mutate=mislabeled)
            self.assertRaisesRegex(ValueError,"wrong first error",binding.verify_fault,*args,
                                   keyed_positive=kp,keyed_control=bad)

    def test_exact_private_guards(self):
        # Both the positive and injected generated sources must contain both
        # original comparisons. A missing or duplicate anchor must abort.
        for name in patch._RT:
            src = (probe.D/"baseline/A1"/(name+".metal")).read_text()
            for arm,faults in payload.FAULTS.items():
                base = payload._instrument(payload.P["diagnostic"](src,arm),arm,None)
                for field,count in (("first",1),("last",2 if arm=="late_rgb" else 1)):
                    anchor = f"if (gp.n != {count}u || gp.{field} != gp.city)"
                    self.assertEqual(base.count(anchor),1)
                    for bad in ("if (false)",anchor+anchor):
                        broken = patch.one(base,anchor,bad)
                        with mock.object(payload,"_instrument",return_value=broken):
                            self.assertRaisesRegex(ValueError,"city guard",w.source,src,arm)
                for fault in (None,)+faults:
                    s = w.source(src,arm,fault,123)
                    self.assertEqual(s.count("if (gp.n != 1u || gp.first != gp.city)"),1)
                    n = 2 if arm=="late_rgb" else 1
                    self.assertEqual(s.count(f"if (gp.n != {n}u || gp.last != gp.city)"),1)
                    self.assertEqual(s.count("gp.cityFlags |= 16u;"),1)
                    self.assertEqual(s.count("gp.cityFlags |= 32u;"),1)
                    self.assertEqual(s.count("gp.city != gp.raw || !f3_injected"),2)
                    self.assertIn(f"point == {w.POINT.get(fault,0)}u",s)
                    if fault in ("forced_share","leader"):
                        expected = 13 if fault=="forced_share" else 4
                        self.assertIn("source}, "+str(expected)+"u)",s)
                        self.assertEqual(s.count(f"f3_fail(gp, 8u, {expected}u);"),1)

    def test_guard_bits_and_inactive_columns(self):
        gp,c,t = fixture()
        for arm,faults in payload.FAULTS.items():
            planes = gp,c,*load_words(arm)
            for fault in (None,)+faults:
                a,m,g = transcript(arm,fault,uniform=fault=="leader")
                plan = w.Plan(g,m,w.plan_digest(t,arm,"r",fault,g,m))
                for col in (1,5,6,7):
                    for bit in (16,32):
                        b = a.copy()
                        b[0,col,0] ^= bit
                        self.assertRaisesRegex(ValueError,"wrong first error",w.check_words,b,t,
                                               planes,arm,"r",fault,plan,twins())
        self.assertNotEqual(w.POINT["leader"],w.POINT["forced_share"])

    def test_first_swap_before_rejected_city(self):
        # Non-accepted glass row is read once. Both stored columns contain
        # that single observation, with neither accepted-city guard executed.
        gp,city,t = fixture()
        arm,fault = "late_rgb","first"
        raw = t.raw.copy()
        raw[0,1] = 0x01000025
        t = replace(t,raw=raw,raw_sha=sha256(raw).hexdigest())
        loads,reads = load_words(arm)
        loads[0,1] = (0xa1000025,0xb0000025)
        reads[0,1,0] = 0xc1000025
        binding.validate_loads(loads,reads,city,arm,t)
        rows = twins().rows(t)
        image = rows ^ mirror.mask(np.arange(len(rows)),123)
        words,expected,groups = transcript(arm,fault,image=image)
        expected[0,1] = True
        words[0,1,:4] = (0xd7111101,37,63,63)
        words[0,1,8:12] = words[0,1,12:] = image[63]
        plan = w.Plan(groups,expected,w.plan_digest(t,arm,"r",fault,groups,expected))
        record = w.check_words(words,t,(gp,city,loads,reads),arm,"r",fault,plan,twins(),image)
        self.assertEqual(record["mirror_column_changes"],{"first":3,"last":1})
        self.assertEqual(record["mirror_changed_pixels"],3)
        self.assertEqual(record["credited_pixels"],0)
        # Controlled decode must recover the original twin's exact bits.
        self.assertTrue(np.array_equal(image[63]^mirror.mask(37^26,123),rows[37]))
        self.assertFalse(np.array_equal(image[63]^mirror.mask(37,123),rows[37]))


if __name__=="__main__":
    unittest.main(verbosity=2)
