"""Synthetic ledger tests. No rendered sample or measured evidence."""
import unittest
from verify import COUNT, GROUP, scan


class Audit(unittest.TestCase):
    def setUp(self):
        self.route=[]
        self.rows=[]
        self.groups=[]
        self.vb=[]
        for s in range(1,COUNT+1):
            self.route.append(dict(serial=s,arm='VO',batches=3,candidates=1,tris=4,candidate_tris=1))
            self.groups.append([s,1,1536,1081,3,0,0,3,1,2])
            self.rows.extend([[s,0,2,6,0,12,0,3,4,0],[s,1,2,6,0,12,3,3,0,5],[s,2,2,6,0,12,6,6,0,8]])
            stamp=[1,s,2*s,2*s+1]
            self.vb.extend([
                stamp+[0,0,0,2,0,0,0,0,3,1,0,0,0,0,0,1,2,1,2],
                stamp+[1,1,1,1,1,.25,.5,.5/32768,0,1,3,0,0,0,0,1,2,1,2],
                stamp+[2,1,0,6,1,.5,.5,.5/32768,6,1,6,0,0,3,3,1,2,1,2],
            ])

    def check(self, vb=True):
        return scan(self.route,iter(self.rows),iter(self.groups),iter(self.vb) if vb else None,1,1)

    def test_complete(self):
        self.assertEqual(self.check(False)['va_port'],30)
        self.assertEqual(self.check()['vb_port'],30)

    def test_empty_frame_needs_controls(self):
        self.rows=self.rows[3:]
        self.vb=self.vb[3:]
        self.route[0].update(batches=0,candidates=0,tris=0,candidate_tris=0)
        self.groups[0][7]=0
        self.assertEqual(self.check()['slots'],3*(COUNT-1))
        self.groups.pop(0)
        with self.assertRaises(ValueError): self.check()

    def test_split_batch_and_truncated_tail(self):
        n=GROUP+1
        self.route[-1].update(batches=n,candidates=0,tris=n,candidate_tris=0)
        self.rows[-3:]=[[COUNT,i,1,1,0,n*3,i*3,3,0,3] for i in range(n)]
        self.groups[-1][7]=GROUP
        self.groups.append([COUNT,1,1536,1081,3,1,GROUP,1,1,2])
        self.check(False)
        self.groups[-1][-1]=0
        with self.assertRaises(ValueError): self.check(False)

    def test_no_missing_or_extra_tail(self):
        for records in (self.route,self.rows,self.groups,self.vb):
            with self.subTest(last=records[-1]):
                last=records.pop()
                with self.assertRaises(ValueError): self.check()
                records.extend([last,last])
                with self.assertRaises(ValueError): self.check()
                records.pop()

    def test_corrupt(self):
        for row,col,val in [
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

    def test_no_vacuous_approval(self):
        for row in self.vb[1::3]:
            row[5:13]=[0,0,2,0,0,0,0,3]
        with self.assertRaisesRegex(ValueError,'insufficient V-B'): self.check()
        for row in self.rows[0::3]: row[8]=0
        for r in self.route: r.update(candidates=0,candidate_tris=0)
        with self.assertRaisesRegex(ValueError,'insufficient V-A'): self.check(False)


if __name__=='__main__':
    unittest.main(verbosity=2)
