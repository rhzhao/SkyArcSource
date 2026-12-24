from inspect_q import *
cases=[
('S01',(2010,220,2853,665)),('S02',(0,635,440,1135)),('S03',(0,1540,720,2007)),('S04',(320,365,1010,715)),('S05',(0,860,850,1140)),('S06',(1760,350,2853,870)),('S09',(35,1210,385,1760)),('S11',(2070,1550,2360,1770)),('S12',(290,615,870,990)),('S13',(1120,1200,1950,1580)),('N01',(2220,800,2853,1450)),('N01',(1500,1040,2200,1630)),('N02',(2220,1030,2853,1460)),('N02',(820,1280,1650,1820)),('N03',(2000,740,2853,1170)),('N04',(1180,1500,2220,2007)),('N05',(300,0,730,230))]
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
