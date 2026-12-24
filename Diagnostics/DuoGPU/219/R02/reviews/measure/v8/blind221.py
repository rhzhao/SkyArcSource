from blind import *
def sets():
 return [('Survey','still',[(221,f,0)for f in ['fixed01','vsFixed','vFixed','facadeFixed','splitFFixed']]),
         ('Nora','nora',[(221,f,0)for f in ['nora01b','nora02','nora04','splitG','facade','splitF','facadeMotion']]),
         ('Dome','seq',[(221,'nora01b',0),(221,'facadeMotion',0)])]
if __name__=='__main__':prepare('02',sets())
