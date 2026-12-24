from common import *
def track(tag):
 base=rows(D/'baseline/route120.csv'); new=rows(D/'logs'/f'{slug(tag)}-track.csv')
 require(len(base)==len(new)==2761,'120Hz length')
 diff=0
 for n,(a,b) in enumerate(zip(base,new)):
  k=round(120*float(a['t']));require(k==n-240,'tick')
  an,bn=a.pop('number'),b.pop('number')
  require(a==b,'track, pose or settings differ')
  require(bn==(an if k<2106 else '5'),'label')
  diff+=int(bn!=an)
 return dict(samples=len(new),position_pose_config='same',new_marker_boundary_s=17.55,label_only=diff)
if __name__=='__main__':print(track(sys.argv[1]))
