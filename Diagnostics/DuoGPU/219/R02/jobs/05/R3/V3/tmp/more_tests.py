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
        merged[0][6],merged[0][11]=2,6
        def run():
            return scan(self.route,iter(self.rows),iter(self.groups),None,1,1,self.flight,
                        iter(self.pages),iter(self.frames),iter(self.v1),merged=iter(merged))
        self.assertEqual(run()['frames'],690)
        for i,col in [(0,2),(0,5),(0,6),(0,7),(0,8),(0,9),(0,11),(0,12),(-1,3)]:
            merged[i][col]+=1
            with self.assertRaisesRegex(ValueError,'merge'):run()
            merged[i][col]-=1
        self.rows[1][9]=1
        with self.assertRaisesRegex(ValueError,'V-A winner'):run()
        self.rows[1][9]=0
        merged.pop()
        with self.assertRaisesRegex(ValueError,'missing merge'):run()

