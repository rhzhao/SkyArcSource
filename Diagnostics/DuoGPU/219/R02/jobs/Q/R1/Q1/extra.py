from inspect_q import *
cases=[('S01', (2210, 60, 2550, 315)), ('S08', (450, 1020, 1160, 1880)), ('S14', (2290, 0, 2700, 360)), ('N02', (360, 1030, 880, 1430)), ('N04', (350, 1370, 1050, 1970))]
for name,box in cases:
 i=int(name[1:]);x0,y0,x1,y1=box;w=x1-x0;h=y1-y0
 sheet=Image.new('RGB',(w,2*(h+25)))
 draw=ImageDraw.Draw(sheet)
 for j,period in enumerate(['Day','Dusk']):
  g=('Survey/' if name[0]=='S' else 'Nora/')+period
  f=f'{i+14*j:02}.png' if name[0]=='S' else f'Nora-{i:02}.png'
  a=get(g,f,'K')
  draw.text((4,j*(h+25)+1),f'{g}/K/{f} {box}',font=ImageFont.load_default(size=14))
  sheet.paste(a.crop(box),(0,j*(h+25)+25))
 sheet.save(out/'tmp'/f'{name}-{x0}.jpg',quality=98,subsampling=0)
