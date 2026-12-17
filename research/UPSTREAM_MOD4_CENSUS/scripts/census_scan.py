#!/usr/bin/env python3
"""Automated feature census of every protocol source file in upstream MultiProtocol (current master
plus every *.ino ever deleted/renamed). Static text heuristics only; family classification is added
separately (manual, documented in UPSTREAM_PROTOCOL_CENSUS.csv 'family_class' with rationale).
Usage: census_scan.py <upstream_repo> <ref> > census_raw.json"""
import subprocess, re, json, sys
repo, ref = sys.argv[1], sys.argv[2]
def git(*a): return subprocess.run(['git','-C',repo]+list(a),capture_output=True,text=True,errors='replace').stdout
files = [f for f in git('ls-tree','--name-only',ref,'Multiprotocol/').split() if f.endswith('.ino')]
deleted = {}
for line in git('log','--all','--diff-filter=D','--name-only','--format=@%h %ad','--date=short','--','Multiprotocol/*.ino').splitlines():
    if line.startswith('@'): cur=line[1:]
    elif line.strip(): deleted.setdefault(line.strip(), cur)
renames = []
for line in git('log','--all','-M','--diff-filter=R','--name-status','--format=@%h %ad','--date=short','--','Multiprotocol/').splitlines():
    if line.startswith('@'): cur=line[1:]
    elif line.startswith('R'):
        p=line.split('\t');
        if p[1].endswith('.ino') or p[2].endswith('.ino'): renames.append(dict(commit=cur,old=p[1],new=p[2]))
def feats(src):
    f={}
    f['xn297'] = bool(re.search(r'XN297_|iface_xn297', src))
    f['enhanced'] = bool(re.search(r'XN297_WriteEnhancedPayload', src))
    f['scrambled'] = 'XN297_SCRAMBLED' in src
    f['unscrambled'] = 'XN297_UNSCRAMBLED' in src
    f['bitrates'] = sorted(set(re.findall(r'XN297_(250K|1M|2M)', src)))
    nch = re.findall(r'#define\s+\w*(?:RF_NUM_CHANNELS|NUM_CHANNELS|_RF_CHANNELS|NUM_RF_CHANNELS|HOP\w*_COUNT|CHANNELS_NUM)\s+(\d+)', src)
    f['num_rf_channels_defines'] = sorted(set(nch))
    f['addr_literals'] = sorted(set(m.replace('\\x','') for m in re.findall(r'SetTXAddr\(\(uint8_t\s*\*\)\s*"((?:\\x[0-9A-Fa-f]{2})+)"', src)))[:6]
    f['hop_from_id'] = bool(re.search(r'hopping_frequency\[[^\]]*\]\s*[+\-|^]?=\s*[^;]*rx_tx_addr', src))
    f['id_sum'] = bool(re.search(r'rx_tx_addr\[\d\]\s*\+\s*rx_tx_addr\[\d\]', src))
    f['mod_or_mask_on_id'] = sorted(set(re.findall(r'rx_tx_addr\[\d\]\s*(?:&\s*0x0?[0-9A-Fa-f]{1,2}|%\s*\d+)', src)))[:6]
    f['hop_index_exprs'] = sorted(set(re.findall(r'XN297_Hopping\(([^;]{1,60})\);', src) + re.findall(r'RFChannel\(\s*hopping_frequency\[([^\]]{1,50})\]', src) + re.findall(r'NRF24L01_05_RF_CH,\s*hopping_frequency\[([^\]]{1,50})\]', src)))[:6]
    f['resend'] = 'ReSendPayload' in src
    f['telemetry_rx'] = bool(re.search(r'XN297_Read(?:Enhanced)?Payload|XN297_IsRX|NRF24L01_ReadPayload', src))
    f['hop_tables'] = len(re.findall(r'const\s+uint8_t\s+\w*(?:hop|freq|chan)\w*\s*\[', src, re.I))
    f['four_ch_hint'] = bool(re.search(r'&\s*0x03\)|&\s*3\)|%\s*4\b', src)) and bool(re.search(r'hopping_frequency', src))
    return f
rows=[]
for fn in files:
    src = git('show', f'{ref}:{fn}')
    r=dict(file=fn.split('/')[-1], status='current'); r.update(feats(src)); rows.append(r)
for fn,c in deleted.items():
    if any(x['file']==fn.split('/')[-1] for x in rows): continue
    commit=c.split()[0]
    src = git('show', f'{commit}^:{fn}')
    r=dict(file=fn.split('/')[-1], status='deleted '+c); r.update(feats(src)); rows.append(r)
json.dump(dict(ref=ref, rows=rows, renames=renames), sys.stdout, indent=1)
