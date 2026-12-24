from scan import *
for t in ['Day','Dusk']:
 ar=np.load('East'+t+'.npy')
 board=Image.new('RGB',(996,20*86))
 p=ImageDraw.Draw(board)
 for j,line in enumerate(ar[:20]):
  y=min(248,int(212+2.7*j+.077*j*j))
  p.text((0,j*86+15),f'{489+j:04}',fill='white')
  for k,img in enumerate(line):board.paste(Image.fromarray(img[y:y+84]),(42+475*k,j*86))
 board.save('coast'+t+'.jpg',quality=97)
