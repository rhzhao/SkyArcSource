exec(open('crops.py').read().split("grid('Port'")[0])
for t in ['Day','Dusk']:
 grid('Port',t,list(range(192,202)),(0,1790,260,2007),5,'train'+t)
grid('Lake','Dusk',[455,456,457,458],(2410,840,2853,1300),2,'ledge')
grid('Roof','Dusk',list(range(540,546)),(0,1650,420,2007),3,'Exit')
grid('East','Day',[489,494,499,504],(1800,1380,2600,2007),2,'Water')
