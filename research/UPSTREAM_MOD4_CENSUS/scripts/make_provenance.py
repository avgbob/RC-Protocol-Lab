import json,os,re,hashlib
D='RC-Protocol-Lab/research/UPSTREAM_MOD4_CENSUS/'
log={os.path.basename(o['file']):o for o in json.load(open('gh_dump/att_fetch_log.json'))}
corpus=json.load(open('gh_dump/corpus.json'))
rows=[]
NEW={'contributor_code':'NEW (not in prior corpus)','user_own_f35_public_attachments':'recovered publicly (TX2 previously missing)','out_of_family_stock':'NEW (out-of-family)','in_family_stock':'re-analysed (already in prior corpus) unless noted'}
for sub in sorted(os.listdir(D+'NEWLY_RECOVERED_PRIMARY_CAPTURES')):
    for f in sorted(os.listdir(D+'NEWLY_RECOVERED_PRIMARY_CAPTURES/'+sub)):
        p=D+'NEWLY_RECOVERED_PRIMARY_CAPTURES/'+sub+'/'+f
        h=hashlib.sha256(open(p,'rb').read()).hexdigest()
        if f in log: src=log[f]['url']; who='attachment, issue #'+str(log[f]['issue'])
        else:
            m=re.match(r'(\d+)_(\d+|body)_([^.]+)',f)
            if m and m.group(2)!='body': src=f"https://github.com/pascallanger/DIY-Multiprotocol-TX-Module/issues/{m.group(1)}#issuecomment-{m.group(2)}"; who='inline comment by '+m.group(3)
            elif m: src=f"https://github.com/pascallanger/DIY-Multiprotocol-TX-Module/issues/{m.group(1)}"; who='inline issue body by '+m.group(3)
            elif f.startswith('542_hexwell'): src='https://paste.c-net.org/GiornoMessed (linked from #542 c2891963251); copy from RC-Protocol-Lab SGF22_ANCESTRY/phase4'; who='hexwell'
            else: src='?'; who='?'
        traffic='MP-generated? no: stock TX' if sub!='contributor_code' else 'source code (not a capture)'
        if 'wiilover22_inline' in f: traffic='stock TX (bad CRC attempt; no order data)'
        rows.append(f"| {sub}/{f} | {h[:16]} | {who} | {src} | {traffic} | {NEW[sub]} |")
md="# Source provenance\n\nAll files fetched 2026-12-17 (America/New_York) with curl from public GitHub URLs (HTTP 200) or extracted verbatim from comment bodies returned by the GitHub REST API. Full SHA-256 values are in ../RAW_CAPTURE_SHA256SUMS.txt.\n\n| File | SHA-256 (prefix) | Origin | Source URL | Traffic type | Status |\n|---|---|---|---|---|---|\n"+"\n".join(rows)+"\n\nNotes: user_own_f35_public_attachments are the user's own captures, re-downloaded from the public PR #1231/#1196 attachments. 1231_36495741 (TX2) is byte-identical (4f911532...) to the TX2 raw AUTO file that research/CROSS_FAMILY_MOD4_VALIDATION listed as missing; 1231_36495742 (TX1) is identical to the previously used Pasted text(20261002-023406).txt (ad513d4f...). Stock versus MultiProtocol traffic was decided from context (owner statement that the stock TX was on) and identity bytes; none of the in-family timing files contains MP-generated flight traffic.\n"
open(D+'provenance/SOURCE_PROVENANCE.md','w').write(md)
print(len(rows))
