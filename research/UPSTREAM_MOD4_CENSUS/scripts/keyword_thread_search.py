import json,re,sys
docs=json.load(open('gh_dump/corpus.json'))
kw=re.compile(r'(hop\w*|order|revers\w*|sorted|scrambl\w*|fixed (?:rf )?channel|resync|re-sync|sync\w*|timing|frequenc\w* table|channel scan|modulo|% ?[45]\b|& ?0?x?03|sequence)',re.I)
nums=[int(x) for x in sys.argv[1].split(',')]
for n in nums:
    ds=sorted([d for d in docs if d['num']==n],key=lambda d:d['date'])
    for d in ds:
        b=d['body'].replace('\r','')
        b=re.sub(r'(?s)\x60\x60\x60.*?\x60\x60\x60','[code]',b)
        hits=[b[max(0,m.start()-140):m.end()+160].replace('\n',' ') for m in kw.finditer(b)]
        if hits:
            print(f"--- #{n} {d['user']} {d['date'][:10]} {d['url'].split('#')[-1][-22:]} ({len(hits)})")
            for h in hits[:2]: print('   ',h)
