from PIL import Image,ImageDraw
im=Image.open('.local/r138/relief.png')
d=ImageDraw.Draw(im)
d.line([(1536+x/16,1536+z/16) for x,z in [(1360,-2478),(1440,-2480),(1590,-2460),(1790,-2525),(2040,-2490),(2300,-2382),(2540,-2368),(2800,-2470),(2960,-2640),(3175,-2710),(3440,-2660),(3682,-2780),(3730,-2794),(3794,-2786),(3820,-2786)]],fill='#307b98',width=4,joint='curve')
im.save('.local/r138/nature.png')
