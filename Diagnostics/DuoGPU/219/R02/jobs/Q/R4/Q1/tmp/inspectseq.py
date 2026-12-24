from scan import *
import sys
for s,fs in groups.items():
 if not Path(idd(s)+'.npy').exists():continue
 ar=np.load(idd(s)+'.npy')
 board=Image.new('RGB',(475*3,350*4)); pen=ImageDraw.Draw(board)
 for row,idx in enumerate([0,10,20,29]):
  for col,im in enumerate([*ar[idx],np.minimum(255,abs(ar[idx,0].astype('int16')-ar[idx,1])*9).astype('uint8')]):
   board.paste(Image.fromarray(im),(col*475,row*350));pen.text((col*475,row*350+334),'%s %s frame-%04d'%(s,['K','L','abs x9'][col],fs[idx]),fill='white')
 board.save(idd(s)+'-sheet.jpg',quality=94)
