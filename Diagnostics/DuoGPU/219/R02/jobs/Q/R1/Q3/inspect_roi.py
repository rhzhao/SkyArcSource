from audit import *
def assemble(name,entries,cols):
 w,h=entries[0][1].size
 out=Image.new('RGB',(cols*w,((len(entries)+cols-1)//cols)*(h+18)))
 dr=ImageDraw.Draw(out)
 for i,(title,im) in enumerate(entries):
  x,y=(i%cols)*w,(i//cols)*(h+18)
  dr.text((x+3,y+1),title,fill='white')
  out.paste(im,(x,y+18))
 out.save('tmp/'+name+'.png')
def crops(group,frames,box,columns,suffix):
 a=[]
 for n in frames:
  name=f'frame-{n:04d}.png'
  im=Image.open(b/group/name)
  a.append((f'{group} {n:04d} {box[:2]}',im.crop(box)))
 assemble(group.replace('/','-')+f'-{frames[0]:04d}-{frames[-1]:04d}-'+suffix,a,columns)
def samples():
 for time in ('Day','Dusk'):
  lab='Nora/'+time
  a=[];c=[]
  for k,g in itertools.groupby(csv.DictReader(open('pairs.csv')),key=lambda r:(r['group'],r['file'])):
   if k[0]!=lab:continue
   rec=max(g,key=lambda r:int(r['different']))
   f=k[1];x,y=int(rec['x']),int(rec['y'])
   for letter in (rec['left'],rec['right']):
    im=Image.open(b/lab/letter/f)
    if letter==rec['left']:a.append((lab+'/'+letter+'/'+f+' ('+str(x)+','+str(y)+')',im.resize((490,345))))
    box=(x-140,max(0,y-90),x+140,max(0,y-90)+180)
    c.append((lab+'/'+letter+'/'+f+' '+str(box[:2]),im.crop(box)))
  assemble('Nora-'+time+'-01-05',a,2)
  assemble('Nora-'+time+'-01-05-detail',c,2)
 a=[]
 for n in (1,6,11,14,15,20,25,28):
  g='Survey/'+('Day' if n<15 else 'Dusk')+'/K'
  a.append((g+f'/{n:02d}',Image.open(b/g/f'{n:02d}.png').resize((380,267))))
 assemble('Survey-01-06-11-14-15-20-25-28',a,2)
if __name__=='__main__':samples()
