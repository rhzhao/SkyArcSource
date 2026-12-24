"""Offline checks for the shared crop and X1. No project builds or GPU calls."""
from dataclasses import replace
from hashlib import sha256
import unittest
import numpy as np
import extract as ex
import fixture as f
import x1 as x


def scan(vertices,width,height,offset=(128,128)):
    """Independent scalar coverage check. Orient each triangle clockwise in y-down space."""
    v=np.rint(vertices*256.).astype(np.int64).tolist()
    ox,oy=offset
    def left(a,b,p):
        return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
    def closed(a,b):
        return b[1]<a[1] or (b[1]==a[1] and b[0]>a[0])
    for t,(a,b,c) in enumerate(v):
        area=left(a,b,c)
        if area==0:
            continue
        flip=area<0
        if flip:
            b,c=c,b
            area=-area
        inc=(closed(b,c),closed(c,a),closed(a,b))
        lo=lambda k:max(0,min(a[k],b[k],c[k])//256)
        hi=lambda k,dim:min(dim,1+max(a[k],b[k],c[k])//256)
        for y in range(lo(1),hi(1,height)):
            for xx in range(lo(0),hi(0,width)):
                p=(256*xx+ox,256*y+oy)
                u=left(b,c,p)
                if u<0 or (u==0 and not inc[0]): continue
                j=left(c,a,p)
                if j<0 or (j==0 and not inc[1]): continue
                k=area-u-j
                if k<0 or (k==0 and not inc[2]): continue
                if flip: j,k=k,j
                yield t,xx,y,u/area,j/area,k/area


def revised(s,operation):
    """CPU-only finite cohort, no claim of complete incoming geometry outside the crop."""
    triangle_keys=('page','first','face','vertex','xy','w','p','tag','paint')
    sample_keys=('x','y','tid','z','bc','edge')
    keep=np.ones(len(s['page']),bool)
    if operation=='remove16': keep=s['page']!=16
    d={k:(a[keep] if k in triangle_keys else a.copy()) for k,a in s.items() if k not in sample_keys}
    if operation=='move16':
        selected=d['page']==16
        d['p'][selected]+=np.array([0.,.125,.25],np.float32)
        xy,w=ex.project(d['p'][selected])
        d['xy'][selected]=xy-d['crop'].astype(np.float32)
        d['w'][selected]=w
    elif operation=='repaint40':
        d['paint'][d['tag']==40,:,0]*=.625
    elif operation not in ('remove16','undo','stable'):
        raise ValueError(operation)
    return dict(**d,**ex.raster(d))


def edited_results(s):
    ref=f.reference(s)
    initial=x.source_ids(s)[ref['id']]
    out=[]
    for epoch,op in enumerate(('remove16','undo','move16','undo','repaint40','undo','repaint40','stable'),2):
        if op!='stable':
            v=revised(s,op)
        scene=epoch if op!="stable" else epoch-1
        stamp=x.Frame(scene=scene,ticket=epoch,domains=(scene,)*5)
        cap=x.capture(v,stamp)
        b,_=x.resolve(v,cap)
        r=f.reference(v)
        after=x.source_ids(v)[r['id']]
        changes=np.any(b['rgba']!=ref['rgba'],axis=2)
        rows={k:int(np.count_nonzero(b[k]!=r[k])) for k in b}
        assert sum(rows.values())==0,(op,rows)
        assert np.array_equal(cap.record[:,:,0],after)
        out.append(dict(epoch=scene,ticket=epoch,operation=op,ids_changed_vs_base=int((after!=initial).sum()),
                        new_background=int(((after==0)&(initial!=0)).sum()),
                        newly_exposed=int(((after!=0)&(initial!=after)).sum()),
                        changed_rgba_vs_base=int(changes.sum()),mismatch_vs_recomputed_F=sum(rows.values()),
                        winner_page16=int(((after>>24)==16).sum()),
                        sha256=sha256(b['rgba'].tobytes()).hexdigest()))
    return out


class X1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=f.load()
        cls.ref=f.reference(cls.s)
        cls.cap=x.capture(cls.s)
        cls.live=cls.ref['vis']>=0
        cls.idx=cls.ref['vis'][cls.live]
        cls.a=f.attrs(cls.s,cls.idx)

    def test_01_frozen(self):
        self.assertTrue(x.frozen_input(self.s))
        self.assertEqual(sha256(self.ref['rgba'].tobytes()).hexdigest(),'00bb27afc64bf39f2740b3426563616b1fa84333b19ad21d9d6244d63dd9a9c7')
        self.assertEqual(len(self.s['tid']),50257)
        self.assertEqual(len(f.depth_passes(self.s)),24523)
        self.assertEqual(len(self.idx),9781)
        self.assertEqual(self.cap.passed,24523)
        self.assertEqual(np.unique(self.a['id']).size,1560)
        self.assertEqual(self.cap.record.nbytes,128*96*16)
        self.assertFalse(self.cap.record.flags.writeable)
        self.assertFalse(self.cap.depth.flags.writeable)
        self.assertEqual(self.cap.record.dtype,np.uint32)

    def test_02_raster(self):
        s=self.s
        rows=np.array(list(scan(s['xy'],128,96)))
        np.testing.assert_array_equal(rows[:,:3],np.stack([s['tid'],s['x'],s['y']],axis=1))
        self.assertEqual(rows[:,3:].astype(np.float32).tobytes(),s['bc'].tobytes())
        z=((np.float32(.55)/s['w'][s['tid']])*rows[:,3:].astype(np.float32)).sum(1)
        np.testing.assert_array_equal(z,s['z'])
        self.assertEqual(int((s['edge'].min(1)==0).sum()),11)

    def test_03_shared_edge_and_degenerate(self):
        xy=np.array([[[0.,0.],[8.,0.],[8.,8.]],[[0.,0.],[8.,8.],[0.,8.]],
                     [[0.,0.],[4.,4.],[8.,8.]]])
        for arr in (xy,xy[:,::-1]):
            for offset in ((128,128),(32,96),(160,32),(96,224),(224,160)):
                with self.subTest(offset=offset):
                    coverage=list(scan(arr,8,8,offset))
                    self.assertEqual(len(coverage),64)
                    self.assertEqual(len(set((u,v) for _,u,v,*_ in coverage)),64)
                    self.assertFalse(any(t==2 for t,*_ in coverage))
                    if offset==(128,128):
                        self.assertEqual(sum(t==0 and u==v for t,u,v,*_ in coverage),8)

    def test_04_full_visibility_exact(self):
        r,a=x.resolve(self.s,self.cap)
        for k in r:
            self.assertEqual(r[k].tobytes(),self.ref[k].tobytes(),k)
        for k in a:
            self.assertEqual(a[k].tobytes(),self.a[k].tobytes(),k)
        np.testing.assert_array_equal(x.source_ids(self.s)[r['id']],self.cap.record[:,:,0])
        np.testing.assert_array_equal(self.cap.record[self.live][:,1:],self.s['bc'][self.idx].view(np.uint32))
        np.testing.assert_array_equal(self.cap.depth,self.ref['depth'])
        self.assertFalse((r['rgba'][~self.live]!=0).any())
        ids=self.cap.record[self.live][:,0]
        np.testing.assert_array_equal(ids>>24,self.s['page'][a['id']])
        np.testing.assert_array_equal(((ids&0xffffff)-1)*3,self.s['first'][a['id']])

    def test_05_no_hidden_fragment_table_in_resolve(self):
        # Disallow a decoder that silently looks up the winner's original row.
        exempt=('x','y','tid','z','bc','edge')
        tri={k:v for k,v in self.s.items() if k not in exempt}
        r,a=x.resolve(tri,self.cap)
        np.testing.assert_array_equal(r['rgba'],self.ref['rgba'])
        self.assertEqual(a['dx'].tobytes(),self.a['dx'].tobytes())
        self.assertEqual(a['dy'].tobytes(),self.a['dy'].tobytes())

    def test_06_equal_depth_and_hidden_draws(self):
        s=self.s
        zmax=self.ref['depth'][s['y'],s['x']]
        self.assertEqual(int((zmax==s['z']).sum()-len(self.idx)),5)
        self.assertEqual(int((zmax>s['z']).sum()),40471)
        strict=x.capture(s,strict=True)
        self.assertEqual(int((strict.record[:,:,0]!=self.cap.record[:,:,0]).sum()),5)
        np.testing.assert_array_equal(strict.depth,self.cap.depth)
        self.assertGreater(self.cap.passed,len(self.idx))

    def test_07_negative_controls(self):
        for kind in x.FORMATS[1:]:
            with self.subTest(kind=kind):
                cap=x.capture(self.s,strict=True) if kind=='strict' else self.cap
                r,a=x.resolve(self.s,cap,kind)
                if kind=='floatgrad':
                    self.assertTrue((a['fp']!=self.a['fp']).any())
                else:
                    self.assertTrue((r['rgba']!=self.ref['rgba']).any())
                if kind in ('bc2','half','affine','flat'):
                    self.assertTrue((a['branch']!=self.a['branch']).any())

    def test_08_disabled_and_excluded(self):
        for changes in ({},{'view':'map'},{'view':'preview'},{'view':'mirror'},{'mode':'eco'},
                        {'period':'night'},{'period':'dusk'},{'serial':324},{'samples':4},{'resources':False}):
            with self.subTest(changes=changes):
                out,route=x.render(self.s,enabled=bool(changes),frame=replace(x.Frame(),**changes))
                self.assertTrue(route.startswith('F_cpu:'))
                np.testing.assert_array_equal(out['rgba'],self.ref['rgba'])
        out,route=x.render(self.s,enabled=True)
        self.assertEqual(route,'X1_cpu')
        np.testing.assert_array_equal(out['rgba'],self.ref['rgba'])

    def test_09_stale_and_incomplete(self):
        a=x.Frame()
        b=replace(a,ticket=2)
        for index in range(5):
            version=[1]*5
            version[index]=2
            out,route=x.render(self.s,True,replace(a,domains=tuple(version)))
            self.assertIsNone(out)
            self.assertTrue(route.startswith('hold:'))
        for calls in ((b,),(a,b),(a,a,b)):
            it=iter(calls)
            out,route=x.render(self.s,True,a,lambda:next(it))
            self.assertIsNone(out)
            self.assertTrue(route.startswith('hold:'))
        bad=dict(self.s,tag=self.s['tag'].copy())
        bad['tag'][7]=37
        self.assertEqual(x.render(bad,True)[1],'hold:scene-needs-new-freeze')
        with self.assertRaises(ValueError):
            x.capture(bad)
        out,route=x.render(self.s,True,replace(a,ticket=0))
        self.assertIsNone(out)

    def test_10_out_of_range_and_corrupt_record(self):
        for key,value in (('page',256),('first',2),('first',0xffffff*3)):
            bad=dict(self.s)
            bad[key]=bad[key].copy()
            bad[key][1]=value
            with self.assertRaises(ValueError):
                x.source_ids(bad)
        duplicate=dict(self.s,first=self.s['first'].copy())
        duplicate['first'][2]=duplicate['first'][1]
        with self.assertRaises(ValueError):
            x.source_ids(duplicate)
        y,u=np.argwhere(self.live)[0]
        for lane,value in ((0,0),(0,0xffffffff),(1,0x7fc00000),(2,0x40000000)):
            data=self.cap.record.copy()
            data[y,u,lane]=value
            with self.assertRaises(ValueError):
                x.resolve(self.s,replace(self.cap,record=data))
        depth=self.cap.depth.copy()
        depth[y,u]=np.nan
        with self.assertRaises(ValueError):
            x.resolve(self.s,replace(self.cap,depth=depth))

    def test_11_dynamic_finite_cohort(self):
        events=edited_results(self.s)
        self.assertEqual(events[0]['winner_page16'],0)
        self.assertEqual(events[0]['ids_changed_vs_base'],4090)
        self.assertTrue(events[0]['newly_exposed']>0)
        self.assertTrue(events[2]['ids_changed_vs_base']>0)
        self.assertTrue(events[4]['changed_rgba_vs_base']>0)
        self.assertEqual(events[4]['ids_changed_vs_base'],0)
        self.assertEqual(events[4]['sha256'],events[6]['sha256'])
        self.assertEqual(events[6]['sha256'],events[7]['sha256'])
        self.assertTrue(all(events[i]['changed_rgba_vs_base']==0 for i in (1,3,5)))

    def test_12_exact_branch_boundaries(self):
        # Full 27 local cases. Only tags found in the sample are shaded here.
        for tag in (*range(38,46),64):
            k=np.float32(tag)
            raw=np.asarray([np.nextafter(k,np.float32(-np.inf)),k,np.nextafter(k,np.float32(np.inf))])
            expected=[-1 if tag==38 else 100,tag,-1 if tag==45 else 100] if tag!=64 else [39]*3
            np.testing.assert_array_equal(f.branch(raw),expected)

    def test_13_exact_ratio_control(self):
        rng=np.random.default_rng(325)
        limit=1<<30
        edges=rng.integers(-(limit-1),limit,50000,dtype=np.int64)
        areas=rng.integers(1,limit,50000,dtype=np.int64)
        areas[1::2]*=-1
        edges=np.r_[edges,[0,0,1,1,3,2**24+1,2**24+3,2**25-1,limit-1]]
        areas=np.r_[areas,[-1,1,1,-2,2,2**24,2**24,2**24,1]]
        result=x.ratio_nearest(edges,areas)
        np.testing.assert_array_equal(result.view(np.uint32),(edges/areas).astype(np.float32).view(np.uint32))
        for n,d in ((1,0),(limit,1),(1,-limit)):
            with self.assertRaises(ValueError): x.ratio_nearest(np.array([n]),np.array([d]))

    def test_14_mixed_ownership(self):
        import mixed
        stats=mixed.check(self.s)
        self.assertGreater(stats['selective_final'],0)
        self.assertGreater(stats['stale_if_skipping_zero_id'],0)
        self.assertEqual(stats['mismatches'],0)

    def test_15_f230_wall_seed_and_uv(self):
        import wall_probe as wall
        tex=wall.table()
        self.assertEqual(sha256(tex.tobytes()).hexdigest(),'41f885b4349ffda0187e65041219ca58ad338a79668a81114f63928307c9c7e1')
        _,rgba=wall.texture(tex,np.array([[0.,0.],[256.,-256.],[-256.,256.]],np.float32))
        self.assertTrue((rgba==np.float32(tex[0,0])/np.float32(255.)).all())
        ref=wall.wall(self.a,tex)
        self.assertEqual(len(ref['branch']),2815)
        for kind in ('X1','bc2','flat'):
            attrs=x.resolve(self.s,self.cap,kind)[1]
            stats=wall.compare(ref,wall.wall(attrs,tex))
            if kind=='X1':
                self.assertTrue(all(value==0 for key,value in stats.items() if key.endswith('_changed')))
            else:
                self.assertGreater(stats['uv_changed'],0)

    def test_16_msl_mask_and_bounds(self):
        import build_msl as b
        original=b.F.read_bytes()
        generated,meta=b.build(original.decode())
        self.assertTrue(generated.encode().startswith(original))
        self.assertEqual((b.M/'X1-daylight.metal').read_bytes(),generated.encode())
        self.assertEqual(len(meta['entries']),8)
        with self.assertRaises(ValueError):
            b.build((original+b' ').decode())
        s=self.s
        for page in (14,15,16,18):
            flags=np.fromfile(b.M/f'page-{page}.bits',dtype='<u4')
            tris=np.flatnonzero(np.unpackbits(flags.view(np.uint8),bitorder='little'))
            np.testing.assert_array_equal(tris,s['first'][s['page']==page]//3)
        xy=np.rint(s['xy'][s['tid']]*256).astype(np.int64)
        p=np.stack([s['x'],s['y']],axis=1)*256+128
        self.assertLessEqual(abs(xy).max(),60000)
        self.assertLessEqual(abs(p[:,None,:]-xy).max(),16000)
        self.assertLessEqual(np.ptp(xy,axis=1).max(),16000)
        self.assertLess(2*16000*(16000+256),1<<30)

if __name__=='__main__':
    unittest.main(verbosity=2)
