"""Synthetic independent replays and real generated-source mutations. No MSL execution."""
from dataclasses import replace
from hashlib import sha256
import io
from pathlib import Path
import struct
import unittest
from unittest.mock import patch as mock
import zlib

import numpy as np

from binding import Page, Truth, TwinRows, validate_loads, verify, verify_fault
from hit_guard import validate
import patch
import payload
import probe
import read_id
from test_probe import capture, planes, FIXTURE_SIZES
from test_hits import sample, bits


def digest(value):
    return sha256(value).hexdigest()


def twins():
    table = np.tile(np.array([0.25,0.375,0.5,360703],"<f4"),(64,1))
    table[1,3] = 0
    return TwinRows(table.tobytes(), np.arange(64,dtype="<u8").tobytes())


def fixture():
    # Separately specified control plan: column 1 fetched an invalid w, 5/6
    # have equal colors, 6 is behind terrain. Water winners include index 0.
    raw = np.array([[0,0x01000001,0,0,0,0x01000025,0x0100003f]+[0x01000000]*4], "<u4")
    reach = np.array([[0]+[900]*9+[850]], "<f4")
    truth = Truth("rev7","21",504,"fixed",digest(twins().objects),digest(twins().table),64,
                  raw,reach,digest(raw),digest(reach))
    gp, city = planes()
    city[0,6] = (0xc100003f,bits(8))
    return gp,city,truth


def load_words(arm):
    # Literal expected transcript; not a translation of the instrumenter.
    first = [0xa0000000,0xa1000001,0xa0000000,0xa0000000,0xa0000000,
             0xa1000025,0xa100003f]+[0xa1000000]*4
    if arm == "late_rgb":
        first[5:7] = [0xa2000025,0xa200003f]
    last = [0xb0000000,0xb0000001,0xb0000000,0xb0000000,0xb0000000,
            0xb1000025,0xb100003f]+[0xb1000000]*4
    original = [0xc0000000,0xc1000001,0xc1000000,0xc1000000,0xc1000000,
                0xc2000025,0xc100003f,0xc3000000,0xc4000000,0xc5000000,0xc6000000]
    return tuple(np.array([list(zip(x,y))], "<u4") for x,y in
                 ((first,last),(original,[0]+[bits(900)]*9+[bits(850)])))


def receipt(rec):
    page = Page(rec["run"],"21","rev7",505,rec["library_sha256"],rec["common"]["package"],
                rec["common"]["resources"],"P-"+rec["run"],"AS-"+rec["run"],4096,0,2048,
                1024,64,3,2,digest(twins().objects),digest(twins().objects),digest(twins().table),
                10,11,14,15,(9,16),digest(b"c03"),digest(b"c05"))
    rec["frames"]["21"]["binding"] = dict(page=page.page,as_id=page.as_id,base=4096,offset=0,
        size15=1024,allocation=2048,triangles=64,slot=3,as_slot=2,order=page.order,
        table=page.table,submitted=11,completed=14,generation="rev7")
    return page


def paired_runs(files, arm):
    gp, city, truth = fixture()
    runs, pages = {}, {}
    for group in ("off","split",arm):
        runs[group] = []
        for variant in ("GP","LOAD"):
            run = group.replace("_","-")+"-"+variant
            p,r = capture(files,group,gp,city,run)
            r["common"]["package"] = digest(run.encode())
            if variant == "LOAD":
                p = p.with_suffix(".f3load")
                src = (probe.D/"baseline/A1/clear_dusk.metal").read_text()
                h = digest(payload.source(src,group).encode())
                r.update(payload="F3-LOAD",library_sha256=h,files={})
                for ext,magic,plane in zip((".f3load",".f3read"),("F3LOADv1","F3READv1"),load_words(group)):
                    header = f"{magic} 11 1 505 21 1 16.80000 3 {h} aaaaaaaaaaaaaaaa 0 0 {run}\n".encode()
                    raw = plane.tobytes()
                    data = header + raw + struct.pack("<I",zlib.crc32(raw))
                    files[p.with_suffix(ext)] = data
                    r["files"]["21"+ext] = digest(data)
            pages[run,"21"] = receipt(r)
            runs[group].append((p,r))
    return runs,pages,truth


class Payload(unittest.TestCase):
    def test_generated_controls(self):
        for lib in patch._RT:
            src = (probe.D/"baseline/A1"/(lib+".metal")).read_text()
            for arm in patch.GP_MODES:
                s = payload.source(src,arm)
                payload.verify_source(src,arm,s)
                self.assertIn("gp.raw = index;\n    gp.candidate = index;",s)
                self.assertIn("j >= (bytes >> 4u)",s)
                self.assertIn("gp.bound = _buffer_sizes.size15;",s)
                self.assertIn("gp.code = 0x07000000u;",patch.block(s,"metal::float4 f3_observe("))
                for before,after in (("page[j], j","page[j ^ 1u], j"),
                                      ("page[j], j","page[j], 37u"),
                                      ("gp.raw = index;", "gp.raw = 37u;"),
                                      ("record.source != gp.raw","false"),
                                      ("j >= (bytes >> 4u)","false")):
                    wrong = patch.one(s,before,after)
                    self.assertRaises(ValueError,payload.verify_source,src,arm,wrong)
                for fault in payload.FAULTS.get(arm,()):
                    wrong = payload.source(src,arm,fault)
                    self.assertNotEqual(wrong,s)
                    payload.verify_source(src,arm,wrong,fault)
                    self.assertRaises(ValueError,payload.verify_source,src,arm,wrong)
                    if fault == "forced_share":
                        self.assertNotIn("if (uniformID && cityID == firstID)",wrong)
                        self.assertIn("simd_broadcast_first(leaderSource)",wrong)
                    else:
                        self.assertEqual(wrong.count("== 37u ? 63u"),3 if fault=="late" else 1)
            for held in ("late_rgb","halfspace_sky"):
                self.assertRaises(ValueError,patch.transform,src,held)
                self.assertRaises(ValueError,probe.host_sources,Path("."),held)
                self.assertRaises(ValueError,payload.host_sources,Path("."),held)

    def test_origin_checks(self):
        gp,c,t = fixture()
        read_id.validate_planes(gp,c,t.reach)
        for arm in patch.GP_MODES:
            a,b = load_words(arm)
            self.assertEqual(validate_loads(a,b,c,arm,t),2 if arm=="late_rgb" else 0)
            for plane,x,k,delta in ((0,5,0,26),(0,5,1,26),(0,6,1,26),(0,1,0,1),
                                    (0,7,0,1<<24),(0,2,0,1<<24),(0,6,1,1<<24),
                                    (1,6,0,26),(1,7,0,1<<24),(1,10,1,1)):
                test = [a.copy(),b.copy()]
                test[plane][0,x,k] ^= delta
                self.assertRaises(ValueError,validate_loads,*test,c,arm,t)
            bad = a.copy()
            bad[0,6,0] = 0xe7000000
            self.assertRaisesRegex(ValueError,"sticky 7",validate_loads,bad,b,c,arm,t)
            wrong = a.copy()
            wrong[0,[5,6],:] = wrong[0,[6,5],:]
            self.assertRaisesRegex(ValueError,"first load",validate_loads,wrong,b,c,arm,t)
            # Both replays coherently swap IDs, preserving the histogram.
            cb,rb = c.copy(),b.copy()
            cb[0,5:7,0] ^= 26
            rb[0,5:7,0] ^= 26
            self.assertRaisesRegex(ValueError,"wrong hardware city",validate_loads,wrong,rb,cb,arm,t)
        a,b = load_words("simd_coalesce")
        a[0,6] = a[0,5]
        self.assertRaisesRegex(ValueError,"first load",validate_loads,a,b,c,"simd_coalesce",t)

    def test_capacity(self):
        _,c,t = fixture()
        a,b = load_words("off")
        a[0,5] = [0xa1ffffff,0xb1ffffff]
        b[0,5,0] = c[0,5,0] = 0xc2ffffff
        raw = t.raw.copy()
        raw[0,5] = 0x01ffffff
        t = replace(t,raw=raw,raw_sha=digest(raw),triangles=1<<24)
        validate_loads(a,b,c,"off",t)
        self.assertRaisesRegex(ValueError,"unmapped",validate_loads,a,b,c,"off",replace(t,triangles=0xffffff))

    def test_boundaries(self):
        gp,c,t = fixture()
        for word,reason in ((bits(.11),None),(bits(.11)-1,"requires review"),
                            (bits(.11-1e-6),"requires review"),(bits(.11-1e-6)-1,"bad city"),
                            (bits(900)-1,None),(bits(900),"bad city"),(bits(901),"bad city")):
            gp[0,5,1] = c[0,5,1] = word
            s = sample()
            s = replace(s,city_hit=replace(s.city_hit,distance_bits=word),winner=(s.winner[0],word))
            if reason:
                self.assertRaisesRegex(ValueError,reason,read_id.validate_planes,gp,c,t.reach)
                self.assertRaisesRegex(ValueError,"requires review" if "review" in reason else "strict reach",
                                       validate,s.key,42,s)
            else:
                read_id.validate_planes(gp,c,t.reach)
                validate(s.key,42,s)
        gp[0,5,1] = c[0,5,1] = bits(700)
        for x,value in ((0,-0.),(5,699),(5,499),(5,1101),(10,851),(10,849),(5,np.nan)):
            reach = t.reach.copy()
            reach[0,x] = value
            self.assertRaises(ValueError,read_id.validate_planes,gp,c,reach)
        self.assertRaises(ValueError,read_id.validate_planes,gp,c,None)

    def test_twin_material_and_object_proof(self):
        _,_,t = fixture()
        baseline = twins()
        baseline.verify(t)
        for field,offset in (("table",63*16),("table",63*16+12),("objects",63*8)):
            raw = bytearray(getattr(baseline,field))
            raw[offset] ^= 26
            invalid = replace(baseline,**{field:bytes(raw)})
            self.assertRaisesRegex(ValueError,"bytes",invalid.verify,t)
            stale = replace(t,order=digest(invalid.objects),table=digest(invalid.table))
            self.assertRaisesRegex(ValueError,"distinct objects",invalid.verify,stale)

    def test_checked_fault_not_digest_rejection(self):
        files = {}
        arm = "late_rgb"
        runs,pages,t = paired_runs(files,arm)
        gp,c,_ = fixture()
        p,r = capture(files,arm,gp,c,"control")
        p = p.with_suffix(".f3load")
        src = (probe.D/"baseline/A1/clear_dusk.metal").read_text()
        h = digest(payload.source(src,arm,"late").encode())
        r.update(fault="late",library_sha256=h,payload="F3-LOAD",files={})
        r["common"]["package"] = digest(b"control")
        pages["control","21"] = receipt(r)
        a,b = load_words(arm)
        mask = np.zeros(t.raw.shape,dtype=bool)
        mask[0,5:7] = True
        a[mask] = (0xe7000000,0)
        b[mask] = 0
        for ext,magic,plane in ((".f3load","F3LOADv1",a),(".f3read","F3READv1",b)):
            header = f"{magic} 11 1 505 21 1 16.80000 3 {h} aaaaaaaaaaaaaaaa 0 0 control\n".encode()
            raw = plane.tobytes()
            data = header + raw + struct.pack("<I",zlib.crc32(raw))
            files[p.with_suffix(ext)] = data
            r["files"]["21"+ext] = digest(data)
        original = Path.open
        def opened(p,*args,**kw):
            return io.BytesIO(files[p]) if p in files else original(p,*args,**kw)
        with mock.object(read_id,"SIZES",FIXTURE_SIZES), mock.object(Path,"open",opened):
            args = ("21","rev7",arm,runs,pages,t,(p,r),"late",twins())
            self.assertEqual(verify_fault(*args,mask)["rejected_pixels"],2)
            self.assertRaisesRegex(ValueError,"positive evidence",read_id.load_pair,
                                   p,"21",r,arm,"rev7",loads=True)
            mask[0,6] = False
            self.assertRaisesRegex(ValueError,"unexpected sticky",verify_fault,*args,mask)
            mask[0,5] = False
            self.assertRaisesRegex(ValueError,"fault plan",verify_fault,*args,mask)
            mask[0,5:7] = True
            files[p] = files[p][:-1]
            self.assertRaisesRegex(ValueError,"CRC",verify_fault,*args,mask)

    def test_immutable_page(self):
        runs,pages,_ = paired_runs({},"late_rgb")
        r = runs["late_rgb"][1][1]
        page = pages[r["run"],"21"]
        page.verify(r,"21",505,"rev7")
        for attr,v in (("slot",4),("as_slot",3),("base",0),("base",4097),("offset",16),
                       ("base",(1<<64)-16),("allocation",1023),("size15",1008),("size15",1025),
                       ("triangles",0),("triangles",1+(1<<24)),("triangles",True),
                       ("snapshot","rev6"),("serial",506),("library","a"*64),("page","other"),
                       ("as_id",""),("as_order",digest(b"other")),("table",digest(b"wrong")),
                       ("sealed",11),("completed",11),("immutable_until",13),("writes",None),
                       ("writes",(10,)),("writes",(12,)),("writes",(14,)),("writes",(15,)),
                       ("c03",""),("c05",page.c03)):
            with self.subTest(field=attr,value=v):
                self.assertRaises(ValueError,replace(page,**{attr:v}).verify,r,"21",505,"rev7")

    def test_independent_runs(self):
        files = {}
        original = Path.open
        def opened(p,*args,**kw):
            return io.BytesIO(files[p]) if p in files else original(p,*args,**kw)
        with mock.object(read_id,"SIZES",FIXTURE_SIZES), mock.object(Path,"open",opened):
            for arm in ("late_rgb","simd_coalesce"):
                runs,pages,t = paired_runs(files,arm)
                args = ("21","rev7",arm,runs,pages,t)
                result = verify(*args)
                self.assertFalse(result["release_approved"])
                self.assertEqual(result["glass_cities"][arm],2)
                self.assertEqual(result["double_reads"][arm],2 if arm=="late_rgb" else 0)
                pair = ("21","rev7",runs["off"][0],runs[arm][0],arm)
                self.assertRaisesRegex(ValueError,"baseline required",read_id.compare_pair,*pair)
                self.assertRaises(ValueError,read_id.compare_pair,*pair,split=runs[arm][0])
                self.assertFalse(read_id.compare_pair(*pair,split=runs["split"][0])["material_identity_proven"])
                self.assertRaises(ValueError,verify,*args[:3],dict(runs,split=runs["off"]),pages,t)
                self.assertRaises(ValueError,verify,*args[:4],{},t)
                for key,v in (("snapshot","rev6"),("frame",503),("camera","other"),("raw_sha",""),
                              ("reach_sha",""),("table","b"*64),("order","a"*64)):
                    self.assertRaises(ValueError,verify,*args[:-1],replace(t,**{key:v}))
                path,r = runs[arm][1]
                r["frames"]["21"]["published"]["as"] = "rev6"
                self.assertRaisesRegex(ValueError,"mixed frame",verify,*args)
                r["frames"]["21"]["published"]["as"] = "rev7"
                files[path] = files[path][:-1]
                self.assertRaisesRegex(ValueError,"CRC",verify,*args)


if __name__ == "__main__":
    unittest.main(verbosity=2)
