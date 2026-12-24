"""Synthetic ledger tests. No rendered sample or measured evidence."""
import unittest
from verify import COUNT, GROUP, FROZEN, scan


class Audit(unittest.TestCase):
    def setUp(self):
        self.route=[]
        self.rows=[]
        self.groups=[]
        self.vb=[]
        self.pages=[]
        self.flight=[]
        self.frames=[]
        self.v1=[]
        for s in range(1,COUNT+1):
            self.route.append(dict(serial=s,library=3,arm='VO',batches=3,candidates=1,tris=4,candidate_tris=1))
            self.frames.append([s,23,1,1,'1'*16,'2'*16,'3'*16])
            self.v1.append([s,'VO',23,22,1,1,3,1,4,1,'1'*16,'2'*16,'3'*16,'3'*16,'1'])
            self.flight.append(dict(w=1536,h=1081,period=1,quality=1))
            for page,(tiles,indices) in enumerate(FROZEN,1):
                self.pages.append([s,page,page+99,tiles,indices,4,2 if page==3 else 4,int(page==2),int(page==2)])
            self.groups.append([s,1,1536,1081,3,0,0,3,1,2])
            self.rows.extend([[s,0,2,6,0,12,0,3,4,0,101],[s,1,2,6,0,12,3,3,0,5,101],[s,2,2,6,0,12,6,6,0,8,101]])
            stamp=[1,s,2*s,2*s+1]
            self.vb.extend([
                stamp+[0,0,0,2,0,0,0,0,3,1,0,0,0,0,0,1,2,1,2],
                stamp+[1,1,1,1,1,.25,.5,.5/32768,0,1,3,0,0,0,0,1,2,1,2],
                stamp+[2,1,0,6,1,.5,.5,.5/32768,6,1,6,0,0,3,3,1,2,1,2],
            ])

        for slot,b in zip(self.rows,self.vb):
            b.extend([slot[1],slot[1]*20,slot[7],1,slot[6],0,0,0])

    def test_zero_zero_cannot_hide_bad_binding(self):
        good=self.check()
        self.assertTrue(good['vb_static_full_only'])
        self.assertFalse(good['vb_proposal_executed'] or good['v_allowed'] or good['image_equivalence_proven'])
        for col in range(23,31):
            self.vb[1][col]+=1
            with self.assertRaisesRegex(ValueError,'VB binding'):self.check()
            self.vb[1][col]-=1

    def controls(self,vb=False,merge=False):
        for s,r in enumerate(self.route,1):
            n=r['batches']
            for g in range(max(1,(n+GROUP-1)//GROUP)):
                yield [s,'VA',g,g*GROUP,min(n-g*GROUP,GROUP),1,1,2]
            if vb and n:
                for g in range((n+GROUP-1)//GROUP):
                    for lane in ("VB-D","VB-I"):
                        yield [s,lane,g,g*GROUP,min(n-g*GROUP,GROUP),1,1,2]
            if merge:
                yield [s,'VM',0,0,3 if 247<=s<=276 and n else int(n>0),1,1,2]

    def check(self, vb=True,controls=None):
        return scan(self.route,iter(self.rows),iter(self.groups),iter(self.vb) if vb else None,1,1,self.flight,iter(self.pages),iter(self.frames),iter(self.v1),controls=self.controls(vb) if controls is None else iter(controls))

    def test_missing_indexed_or_wrong_lane(self):
        good=list(self.controls(True))
        for i in (0,1,2,-1):
            for col in (1,3,4,5,6,7):
                rows=good.copy()
                rows[i]=rows[i].copy()
                rows[i][col]='bad' if col==1 else 99
                with self.assertRaises(ValueError):self.check(controls=rows)
        with self.assertRaises(ValueError):self.check(controls=good[:-1])
        with self.assertRaises(ValueError):self.check(controls=good+good[-1:])

    def test_complete(self):
        self.assertEqual(self.check(False)['va_port'],30)
        self.assertEqual(self.check()['vb_port'],30)

    def empty_tail(self,start):
        self.rows=self.rows[:3*(start-1)]
        self.vb=self.vb[:3*(start-1)]
        for i in range(start-1,COUNT):
            self.route[i].update(batches=0,candidates=0,tris=0,candidate_tris=0)
            self.groups[i][7]=0
            self.v1[i][6:10]=[0,0,0,0]
            self.pages[i*len(FROZEN)+1][-2:]=[0,0]

    def test_empty_tail_must_have_pages_selection_draw_ledger_and_controls(self):
        self.empty_tail(652)
        self.assertEqual(self.check()['independent_empty_frames'],list(range(652,691)))
        last=(COUNT-1)*len(FROZEN)+1
        self.pages[last][-2:]=[1,1]
        with self.assertRaisesRegex(ValueError,'unexplained empty'): self.check()
        self.pages[last][-2:]=[0,0]
        self.groups[-1][-1]=0
        with self.assertRaises(ValueError): self.check()
        self.groups[-1][-1]=2
        self.pages.pop()
        with self.assertRaises(ValueError): self.check()

    def test_all_empty_is_not_proof(self):
        self.empty_tail(1)
        with self.assertRaisesRegex(ValueError,'insufficient V-A'): self.check(False)

    def test_split_batch_and_truncated_tail(self):
        n=GROUP+1
        self.route[-1].update(batches=n,candidates=0,tris=n,candidate_tris=0)
        self.v1[-1][6:10]=[n,0,n,0]
        self.rows[-3:]=[[COUNT,i,2,1,0,n*3,i*3,3,0,3,101] for i in range(n)]
        self.groups[-1][7]=GROUP
        self.groups.append([COUNT,1,1536,1081,3,1,GROUP,1,1,2])
        self.check(False)
        self.groups[-1][-1]=0
        with self.assertRaises(ValueError): self.check(False)

    def test_no_missing_or_extra_tail(self):
        for records in (self.route,self.flight,self.rows,self.groups,self.vb,self.pages,self.frames,self.v1):
            with self.subTest(last=records[-1]):
                last=records.pop()
                with self.assertRaises(ValueError): self.check()
                records.extend([last,last])
                with self.assertRaises(ValueError): self.check()
                records.pop()

    def test_short_page_rejects_target_or_proposal_at_even_and_odd_start(self):
        # Build an otherwise valid first frame. Keep coverage elsewhere.
        self.rows[0][8]=0
        self.v1[0][7]=self.v1[0][9]=0
        self.route[0].update(candidates=0,candidate_tris=0)
        self.pages[1][-2:]=[0,0]
        self.pages[2][-2:]=[1,1]
        for first in [0,44313,48639]:
            for i in range(3):
                s=self.rows[i]
                s[2],s[4],s[5],s[6],s[10]=3,first,first+12,first+3*i,102
                self.vb[i][27]=s[6]
                self.vb[i][5:15]=[0,0,2,0,0,0,0,s[7],1,s[6]]
            self.check()
            for change in ([1,0,2,0],[0,0,3,0],[1,1,1,1]):
                prev=self.vb[0][:]
                self.vb[0][5:9]=change
                if change[1]:
                    self.vb[0][9:13]=[.25,.5,.5/32768,0]
                with self.assertRaisesRegex(ValueError,'VB short page'):self.check()
                self.vb[0]=prev
            self.rows[0][8]=1
            with self.assertRaisesRegex(ValueError,'range'):self.check(False)
            self.rows[0][8]=0

    def test_port_positive_geometry_required_for_va_and_vb(self):
        for s in range(247,277):
            self.vb[3*(s-1)+2][17:19]=[0,0]
        with self.assertRaisesRegex(ValueError,'insufficient V-B'):self.check()
        for s in range(247,277):
            for i in range(3): self.rows[3*(s-1)+i][9]=0
        with self.assertRaisesRegex(ValueError,'insufficient V-A'):self.check(False)

    def test_merged_rebuild_and_corruption(self):
        self.empty_tail(652)
        self.rows[1][8:10]=[1,0]
        self.route[0].update(candidates=2,candidate_tris=2)
        self.v1[0][7]=self.v1[0][9]=2
        merged=[[serial,0,1,2,0]+([0,1,2,6,101,0,3,0] if serial<=651 else [0]*8)
                for serial in range(1,691)]
        for k in range(276,246,-1):
            merged[k:k]=[[k,0,1,2,1,1,2,2,6,101,3,6,5],[k,0,1,2,2,2,3,2,6,101,6,12,8]]
        merged[0][6],merged[0][11]=2,6
        def run():
            return scan(self.route,iter(self.rows),iter(self.groups),None,1,1,self.flight,
                        iter(self.pages),iter(self.frames),iter(self.v1),controls=self.controls(merge=True),merged=iter(merged))
        self.assertEqual(run()['vm_visible'],60)
        for col in (1,2):
            self.rows[3*249+col][9]=0
            merged[246+3*3+col][12]=0
        self.assertEqual(run()['vm_visible'],58)
        for i,col in [(0,2),(0,5),(0,6),(0,7),(0,8),(0,9),(0,11),(0,12),(250,12),(-1,3)]:
            merged[i][col]+=1
            with self.assertRaisesRegex(ValueError,'merge'):run()
            merged[i][col]-=1
        self.rows[1][9]=1
        with self.assertRaisesRegex(ValueError,'V-A winner'):run()
        self.rows[1][9]=0
        merged.pop()
        with self.assertRaisesRegex(ValueError,'missing merge'):run()

    def test_merge_cross_parent_or_gap(self):
        self.rows[0][5]=3
        for row in self.rows[1:3]:row[3:5]=[7,3]
        self.rows[1][8:10]=[2,0]
        self.route[0].update(candidates=2,candidate_tris=2)
        self.v1[0][7]=self.v1[0][9]=2
        self.pages[1][7]=self.v1[0][4]=self.frames[0][2]=2
        def first_spans():
            result=[]
            scan(self.route,iter(self.rows),iter(self.groups),None,1,1,self.flight,iter(self.pages),iter(self.frames),
                 iter(self.v1),controls=self.controls(),plan=lambda s,n,r,sp:result.append(sp))
            return result[0]
        self.assertEqual(first_spans(),[[0,2,2,6,101,0,6]])
        for row in self.rows[1:3]:
            for col in (4,5,6):row[col]+=3
        self.pages[1][8]=self.v1[0][5]=self.frames[0][3]=2
        self.assertEqual(first_spans(),[[0,1,2,6,101,0,3],[1,2,2,7,101,6,9]])

    def test_corrupt(self):
        for row,col,val in [
                (self.v1[-1],13,'e'*16),(self.v1[2],10,'4'*16),(self.v1[4],14,'0'),
                (self.frames[7],5,'3'*16),(self.frames[12],6,'f'*16),
                (self.pages[0],2,0),(self.pages[0],2,101),(self.pages[2],6,4),
                (self.pages[-1],2,2**32+121),(self.pages[-1],3,17),(self.pages[1],7,2),
                (self.pages[1],8,0),(self.rows[1],10,111),(self.flight[-1],'w',1280),
                (self.rows[0],9,1),(self.rows[1],6,0),(self.rows[2],1,1),
                (self.groups[1],8,0),(self.groups[1],9,1),(self.groups[1],4,2),
                (self.vb[3],2,2),(self.vb[0],0,0),(self.vb[1],5,0),
                (self.vb[1],10,.25),(self.vb[1],10,0),(self.vb[1],12,3),
                (self.vb[1],14,2),(self.vb[1],17,1),(self.vb[1],22,0),
                (self.vb[2],18,4),(self.vb[2],9,float('nan'))]:
            with self.subTest(row=row,col=col,val=val):
                original=row[col]
                row[col]=val
                with self.assertRaises(ValueError): self.check()
                row[col]=original

    def test_actual_route_metadata(self):
        for f,g,r in zip(self.flight,self.groups,self.route):
            f.update(w=1700,h=900)
            r['library']=1
            g[2:5]=[1700,900,1]
        self.assertEqual(self.check()['compact_a_draws'],COUNT)
        self.groups[-1][4]=3
        with self.assertRaises(ValueError):self.check(False)

    def test_no_interior_skip_across_parent_boundary(self):
        r=self.rows[:3]
        r[0][8]=0
        r[1][8:10]=[1,0]
        r[0][5]=r[1][5]=6
        r[2][3:5]=[7,6]
        self.pages[1][7]=self.v1[0][4]=self.frames[0][2]=2
        with self.assertRaisesRegex(ValueError,'interior skip'): self.check(False)
        r[2][4:7]=[9,15,9]
        self.pages[1][8]=self.v1[0][5]=self.frames[0][3]=2
        self.check(False)

    def test_no_vacuous_approval(self):
        for row in self.vb[1::3]:
            row[5:13]=[0,0,2,0,0,0,0,3]
        with self.assertRaisesRegex(ValueError,'insufficient V-B'): self.check()
        for row in self.rows[0::3]: row[8]=0
        for r in self.route: r.update(candidates=0,candidate_tris=0)
        for row in self.v1:row[7]=row[9]=0
        with self.assertRaisesRegex(ValueError,'insufficient V-A'): self.check(False)


if __name__=='__main__':
    unittest.main(verbosity=2)
