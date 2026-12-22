"""Pass the kit and recorder ZIPs. Read as data only."""
import hashlib, json, sys, zipfile
from pathlib import Path
from subprocess import check_output

def digest(data):
    return hashlib.sha256(data).hexdigest()

out={}
for file,expected in zip(sys.argv[1:],['f54ea7c756e746672a08a40c8fd2fb682d4ce18fb35ca80ca3a94541f10bb372','7b8bb1d5ac1161af8f9b14c0157e43e8b86511d6860ded6de9a2a5f3485479be'],strict=True):
    f=Path(file)
    assert digest(f.read_bytes())==expected
    z=zipfile.ZipFile(f)
    entries={n:digest(z.read(n)) for n in z.namelist() if not n.endswith('/')}
    out[f.name]=dict(sha256=expected,files=len(entries),size=f.stat().st_size)
    if f.name.startswith('P51'):
        out[f.name]['members']=entries
        top=next(iter(entries)).split('/')[0]+'/'
        for line in z.read(top+'SHA256SUMS.txt').decode().splitlines():
            h,p=line.split(None,1)
            assert entries[top+p]==h
    else:
        match=[]
        for n,h in entries.items():
            if n.endswith(('.lines','/xn297_py.py')):
                p=n.split('/',1)[1]
                obj='63c8ff0a5a84cc9e3244033c80766387421e1546:hopdiag-ng/'+p
                assert digest(check_output(['git','show',obj]))==h,p
                match.append(p)
        out[f.name]['fixture_lines_and_decoder_verified']=len(match)
Path('supplements.json').write_text(json.dumps(out,indent=2)+'\n')
