import csv,sys
def data(d):
 return [r for r in csv.DictReader(open('runs/'+d+'/quality.csv')) if r['arm']=='1']
for name in sys.argv[1:]:
 print(name)
 b=data('base');c=data(name)
 for k in ['main_tris','mirror_tris','rmse_to_truth']:
  a=[float(r[k]) for r in b];x=[float(r[k]) for r in c];print(k,sum(a),sum(x),round(100*(sum(x)/sum(a)-1),3),[round(100*(v/u-1),3) for u,v in zip(a,x)])
