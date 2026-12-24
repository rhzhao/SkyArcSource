from screen import *
from pathlib import Path
s=Path('hit.cpp').read_text()
s=s[:s.index('int main(')]+"""
int main(){
 Acc water,land;
 ifstream pipe("fallfaces.bin",ios::binary);F t;
 while(pipe.read((char*)&t,sizeof t)){
    if(t.part==7.)water.fs.push_back(t);else land.fs.push_back(t);
 }
 assert(!water.fs.empty()&&!land.fs.empty());water.make(0,water.fs.size());land.make(0,land.fs.size());
 ifstream r("fallrays.txt");
 int x,y;V p,d;
 printf("x,y,surface,front_m,land_m,water_m,height,wx,wz,water_tag,water_slope\\n");
 while(r>>x>>y>>p.x>>p.y>>p.z>>d.x>>d.y>>d.z){
    auto a=water.hit(p,d,.55,1e6),b=land.hit(p,d,.55,1e6);
    auto h=min(a.dist,b.dist); assert(h<1e6);double scale=sqrt(d.dot(d));
    auto q=p+d*h;
    printf("%d,%d,%s,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.4f,%.3f\\n",x,y,a.dist<b.dist?"water":"land",h*scale,b.id>=0?b.dist*scale:-1,a.id>=0?a.dist*scale:-1,q.y,q.x,q.z,a.id>=0?water.fs[a.id].key:-1,a.id>=0?water.fs[a.id].cl:-1);
 }
}
"""
Path('fall-scan.cpp').write_text(s)
with (temp/'fallrays.txt').open('w') as fp:
 for y in range(1450,1660):
    x=np.arange(64.,248.)
    o,ds=ray('09',x,np.full_like(x,y))
    for a,d in zip(x,ds):print(int(a),y,*o,*d,file=fp)
