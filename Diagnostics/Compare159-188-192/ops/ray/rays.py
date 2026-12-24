from screen import *
with (temp/'sun-rays.txt').open('w') as f:
 for i,left,top,right,bottom,step,sun in [('06',389,1530,604,1765,2,[.63,.92,.42]),('40',2240,750,2440,842,1,[-.285,.086,-1])]:
    d=np.array(sun);d/=np.linalg.norm(d)
    for y in range(top,bottom,step):
        for x in range(left,right,step):
            eye,direction=ray(i,x,y)
            print(i,x,y,*eye,*direction,*d,-999,file=f)
