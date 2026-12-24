import re
def transform(src, mode='on'):
    if mode == 'off': return src
    return src.replace('[[buffer(1)]]', '[[buffer(2)]]', 1).replace('hit.distance - 0.002f', 'hit.distance - 0.003f')
