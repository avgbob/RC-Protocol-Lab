"""Compare every generated output, allowing only inventory JSON key order."""
from pathlib import Path
import json,sys
src=Path('original/data')
out=Path(sys.argv[1])/'data'
def files(p):
    return {f.relative_to(p) for f in p.rglob('*') if f.is_file()}
manual=Path('comparison/contributor_log_decision_table.csv')
assert files(src)==files(out)|{manual}
same=0
for name in sorted(files(out)):
    a,b=(src/name).read_bytes(),(out/name).read_bytes()
    if a==b:
        same+=1
    else:
        assert name==Path('integrity/inventory.json') and json.loads(a)==json.loads(b),name
        print(name,'JSON equal, serialization differs')
print(same,'byte-identical of',len(files(out)),'generated')
for n in [1,4,5,6,7,8,9]:
    log,=Path('original/logs').glob(f'{n:02}_*')
    assert log.read_bytes()==(out.parent/'logs'/log.name).read_bytes(),log
    print(log.name,'identical')
