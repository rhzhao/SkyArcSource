import sys
sys.path.insert(0,'.')
import zero
zero.compile_cpu=lambda *x:None
zero.run(sys.argv[1])
