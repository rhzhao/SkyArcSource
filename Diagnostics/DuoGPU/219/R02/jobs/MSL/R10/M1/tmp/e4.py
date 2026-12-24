import pathlib
p = pathlib.Path('negctl.py'); s = p.read_text()
old = "        expect('M4-R8-01', 'visibility 越界当作没有记录：缺证', j['fields']['选库规则']['state'] == '缺证')"
assert s.count(old) == 1
s = s.replace(old, "        expect('M4-R9-05', 'visibility 取值越界（9）是非法值，不当作没有记录：违例', j['fields']['选库规则']['state'] == '违例')")
p.write_text(s); print('ok')
