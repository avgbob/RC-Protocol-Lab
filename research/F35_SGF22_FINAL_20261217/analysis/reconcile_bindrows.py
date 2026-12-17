#!/usr/bin/env python3
"""Reconcile host bindrows results (hdbridge/results/*.json) with sessions rebuilt from raw logs
by reaudit_rows.py. A block's pre and post LIVE windows are matched to raw sessions by the
F-record tour logged at START. Checks: identity bytes and transmitted row agree, host reply
count <= raw session count (host counts only an armed sub-window), responding/silent class agrees,
and recomputes the outcome from raw counts alone.
Usage: reconcile_bindrows.py SESSIONS_CSV RESULT_JSON [RESULT_JSON ...]"""
import sys, csv, json, re
def main(scsv, results):
    S={int(r['F_tour']):r for r in csv.DictReader(open(scsv)) if r['F_tour']}
    out=[]
    for rp in results:
        d=json.load(open(rp))
        for c in d['commands']:
            m=re.search(r'BINDROWS (\{.*\})', c['output'])
            if not m: continue
            br=json.loads(m.group(1)); resp_raw=set(); allrows=set(); ok=True
            for b in br['blocks']:
                allrows.add(b['row']); blk_resp=False
                for ph in ('pre','post'):
                    if ph not in b: continue
                    F=b[ph]['F']; tour=int(F[1]); r=S.get(tour)
                    rec=dict(result=rp.split('/')[-1],identity=br['identity'],cycle=b['cycle'],row=b['row'],phase=ph,F_tour=tour,
                             host_replies=b[ph]['replies'],host_windows=b[ph]['windows'],host_valid=b.get('valid'))
                    if r is None: rec.update(raw_session='MISSING'); ok=False
                    else:
                        idok = r['id']==br['identity'] and int(r['row_tx'])==b['row']
                        rec.update(raw_session=r['session'],raw_id=r['id'],raw_row_tx=r['row_tx'],raw_crc_ok=r['crc_logged']==r['crc_calc'],
                                   raw_replies=int(r['replies']),raw_off_row=int(r['replies_off_row']),raw_windows=int(r['windows']),
                                   raw_by_ch=r['replies_by_ch'],id_row_agree=idok,host_le_raw=b[ph]['replies']<=int(r['replies']),
                                   class_agree=(b[ph]['replies']>0)==(int(r['replies'])>0))
                        if int(r['replies'])>0: blk_resp=True
                        ok &= idok and rec['host_le_raw'] and rec['class_agree'] and rec['raw_crc_ok'] and int(r['replies_off_row'])==0
                    out.append(rec)
                if blk_resp: resp_raw.add(b['row'])
            rr=sorted(resp_raw)
            raw_outcome = 'NEITHER' if not rr else ('ONLY_ROW_%d'%rr[0] if len(rr)==1 else 'MULTIPLE_'+'_'.join(map(str,rr)))
            print(f"{rp.split('/')[-1]}: identity {br['identity']} rows {br['rows']} host_outcome={br.get('outcome')} raw_outcome={raw_outcome} checks_ok={ok} bind_ack={br.get('bind_ack')} ack_cycles={br.get('bind_record',{}).get('ack_cycles')} stale_ack={br.get('stale_ack')}")
    keys=[]; [keys.append(k) for r in out for k in r if k not in keys]
    w=csv.DictWriter(sys.stdout if False else open(scsv.replace('.csv','_reconcile.csv'),'w',newline=''),fieldnames=keys); w.writeheader(); w.writerows(out)
if __name__=='__main__': main(sys.argv[1], sys.argv[2:])
