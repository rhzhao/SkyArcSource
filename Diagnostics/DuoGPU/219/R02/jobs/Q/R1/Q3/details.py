from inspect_roi import *
areas=[
 ('Dome/Day/K',251,256,(390,500,690,730),3,'city'),
 ('Dome/Day/K',262,267,(1240,1080,1570,1330),3,'tail'),
 ('Dome/Day/K',275,280,(1430,400,1720,680),3,'windows'),
 ('Dome/Day/K',275,280,(1070,1380,1540,1950),3,'dome'),
 ('Dome/Dusk/K',254,259,(1090,1160,1530,1620),3,'dome'),
 ('Dome/Dusk/K',259,264,(0,1090,320,1340),3,'edge'),
 ('Dome/Dusk/K',270,275,(1410,400,1760,700),3,'towers'),
 ('Dome/Dusk/K',275,280,(1550,500,1930,810),3,'shore'),
 ('East/Day/K',506,511,(1950,860,2300,1100),3,'wing'),
 ('East/Day/K',510,518,(1500,1080,1900,1360),3,'tail'),
 ('East/Day/K',510,515,(1190,1650,1490,2007),3,'base'),
 ('East/Dusk/K',503,508,(2030,930,2370,1210),3,'wing'),
 ('East/Dusk/K',507,512,(750,1560,1150,2000),3,'shore'),
 ('East/Dusk/K',510,518,(2040,920,2370,1210),3,'wing'),
 ('East/Dusk/K',513,518,(1120,1090,1510,1390),3,'tail')]
if __name__=='__main__':
 for lab,f,t,box,col,name in areas:crops(lab,range(f,t+1),box,col,name)
