import json,re,os
docs=json.load(open('gh_dump/corpus.json'))
os.makedirs('inline_dumps',exist_ok=True)
sel=[d for d in docs if re.search(r'Time between CH',d['body'])]
for d in sel:
    cid=d['url'].split('issuecomment-')[-1] if 'issuecomment-' in d['url'] else 'body'
    fn=f"inline_dumps/{d['num']}_{cid}_{d['user']}.txt"
    open(fn,'w').write(d['body'].replace('\r',''))
    print(fn)
