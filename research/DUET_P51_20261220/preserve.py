"""Verify original archive and preserve non-duplicate contents. Run here."""
from pathlib import Path
import hashlib, io, json, subprocess, sys, zipfile

def sha(b):
    return hashlib.sha256(b).hexdigest()

def git(repo,*args):
    return subprocess.check_output(['git','-C',repo,*args])

zpath=Path(sys.argv[1])
digest=sha(zpath.read_bytes())
assert digest=='1aefea54c14d0ac17abf3ab1d7ffdd3b02669fc5fbca5b4767ed4401c3b7952c'
lab='../../'
tx='../../../DIY-Multiprotocol-TX-Module'
beta='63c8ff0a5a84cc9e3244033c80766387421e1546'
v13='0030585a9302fcad39c986c70af89b88bbd3eb58'
index={}
for name,repo in [('lab',lab),('tx',tx)]:
    for row in Path(name+'.heads').read_text().splitlines():
        rev,ref=row.split()
        for entry in git(repo,'ls-tree','-r',rev).decode().splitlines():
            info,path=entry.split('\t',1)
            index.setdefault(info.split()[-1],[]).append([name,ref[11:],path])
manifest=dict(archive='P51_forensics_20261220_v3_closing.zip',bytes=zpath.stat().st_size,
              sha256=digest,fixtures=beta,firmware=v13,members={},exports={})
with zipfile.ZipFile(zpath) as z:
    for key in z.namelist():
        raw=z.read(key)
        oid=hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()
        target=Path('original')/key.split('/',1)[1]
        rec=manifest['members'][key]=dict(size=len(raw),sha256=sha(raw),matches=index.get(oid,[]))
        if key.endswith('.pyc'):
            rec['excluded']='bytecode'
        elif key.endswith('.zip'):
            rec['excluded']='identical fixture files'
            sub=zipfile.ZipFile(io.BytesIO(raw))
            names=sub.namelist()
            prefix=names[0].split('/')[0]+'/'
            session='P51-R'+('1' if '100101' in prefix else '2')+'-'+prefix[:15]
            base='hopdiag-ng/tests/fixtures/c1_hw_20261219/'+session+'/'
            files={}
            for n in names:
                assert n.startswith(prefix)
                rel=n[len(prefix):]
                p=rel.split('/',2)[2] if rel.startswith('sessions/') else rel
                data=sub.read(n)
                assert p not in files and data==git(lab,'show',beta+':'+base+p)
                files[p]=sha(data)
            assert set(git(lab,'ls-tree','--name-only','-r',beta+':'+base[:-1]).decode().splitlines())==set(files)|{'SOURCE.md'}
            sums=sub.read(prefix+'SHA256SUMS.txt').decode().splitlines()
            for s in sums:
                h,p=s.split(None,1)
                assert sha(sub.read(prefix+p))==h
            manifest['exports'][base]=files
            print(session,len(files),len(sums))
        else:
            if rec['matches']: print(key,len(rec['matches']))
            if key.endswith('.ino'): assert raw==git(tx,'show',v13+':Multiprotocol/SGF22_nrf24l01.ino')
            rec['saved']=str(target)
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists(): assert target.read_bytes()==raw
            else: target.write_bytes(raw)
Path('manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
