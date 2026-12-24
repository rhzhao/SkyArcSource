from blind import prepare
scenes=[('Port','nora04','fPortMotion'),('Lake','aLakeMotion','fLakeMotion'),('East','nora02','fEastMotion'),('Roof','aRoofMotion','fRoofMotion2')]
if __name__=='__main__':
 prepare('03',[(name,'seq',[(221,l,0),(221,r,0)])for name,l,r in scenes])
