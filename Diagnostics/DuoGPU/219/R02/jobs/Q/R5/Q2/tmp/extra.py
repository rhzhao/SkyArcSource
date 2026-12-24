from roi import *
def survey(i):
 return next(k for k,s in rows[:32] if k.endswith(f'/{i:02}.png'))
make('01-15-18-21',[(survey(i),x,y) for i,x,y in [(1,435,1410),(15,435,1410),(18,210,1120),(21,1970,1520)]],875,475,2)
make('22-24-35-49',[(survey(i),x,y) for i,x,y in [(22,340,1040),(24,480,575),(35,1960,1525),(49,1960,1525)]],872,470,2)
make('DYN-05-long',[(get('Dusk',c,5),x,y) for x,y in [(330,530),(820,1030)] for c in 'QR'],820,540,2)
make('DYN-01-shadow',[(get('Dusk',c,1),1050,880) for c in 'MQ'],800,746,2)
