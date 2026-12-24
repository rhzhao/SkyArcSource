exec(open('/tmp/sky163/compare.py').read().split('sheet([1')[0])
sheet([13,14,15,16],'out4',424)
sheet([18,20,21,23],'out5',424)
def flight(path):
 canvas=Image.new('RGB',(780,4*260))
 for j in range(8):
  im=Image.open(path/f'{33+j:02d}.png').resize((390,244))
  canvas.paste(im,(j%2*390,j//2*260+16))
  ImageDraw.Draw(canvas).text((j%2*390,j//2*260),str(33+j))
 canvas.save(p/'out6.jpg',quality=94)
flight(p/dirs[-1])
