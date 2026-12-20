"""Index research inputs and transmitter variants at pinned tips."""
import re, subprocess
from pathlib import Path
for repo,key in [('..','lab'),('../../DIY-Multiprotocol-TX-Module','tx')]:
    index={}
    for line in Path(key+'.heads').read_text().splitlines():
        sha,ref=line.split()
        tree=subprocess.check_output(['git','-C',repo,'ls-tree','-r',sha]).decode()
        for row in tree.splitlines():
            info,path=row.split('\t',1)
            if key=='lab':
                keep=re.search(r'\.(lines|log|log.gz|tar.xz|zip|sr|sal|vcd|sigmf-data)$|model[^/]*\.py$|/rx_models.py$|/family_models.py$',path,re.I)
            else:
                keep=re.search(r'^Multiprotocol/.*(SGF22|XN297|SAYZON|F35).*\.(ino|h)$',path,re.I)
            if keep:index.setdefault((path,info.split()[-1]),[]).append(ref[11:])
    with open(key+'.tsv','w') as out:
        print('path','blob','branches',sep='\t',file=out)
        for (path,blob),refs in sorted(index.items()):
            print(path,blob,','.join(refs),sep='\t',file=out)
