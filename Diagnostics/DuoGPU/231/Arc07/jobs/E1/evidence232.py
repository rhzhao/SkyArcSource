"""Generate once or independently recheck the retained offline evidence, including malformed cases."""
import hashlib
import json
from pathlib import Path
import os
import sys

HERE=Path(__file__).resolve().parent
def rows(folder):
    for path in sorted(folder.rglob('*')):
        name=path.relative_to(folder).as_posix()
        if name=='evidence.jsonl':
            continue
        if path.is_symlink():
            row=dict(path=name,kind='symlink',target=os.readlink(path))
        elif path.is_dir():
            row=dict(path=name,kind='directory')
        elif path.is_file():
            row=dict(path=name,kind='file',bytes=path.stat().st_size,
                     sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        else:
            raise ValueError('Unexpected entry '+name)
        yield json.dumps(row,sort_keys=True,separators=(',',':'))+'\n'

def main():
    run=sys.argv[1]
    if not run.isalnum():
        raise ValueError('Use an existing alphanumeric sample ID')
    folder=HERE/'samples'/run
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError('Bad sample root')
    index=folder/'evidence.jsonl'
    if sys.argv[2:]==['--create']:
        with index.open('x') as stream:
            stream.writelines(rows(folder))
    elif sys.argv[2:]:
        raise ValueError('Unexpected options')
    if index.is_symlink():
        raise ValueError('Linked index')
    content=index.read_text()
    if content!=''.join(rows(folder)):
        raise ValueError('Evidence changed')
    print(run, 'verified entries',len(content.splitlines()))
if __name__=='__main__':main()
