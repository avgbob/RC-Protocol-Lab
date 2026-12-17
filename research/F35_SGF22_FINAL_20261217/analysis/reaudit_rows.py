#!/usr/bin/env python3
"""Independent re-audit of HOPDIAG 3.4.1 row experiments from raw logs only.

Reads a raw host log (lines '<utc> <record>*XX' and '# <utc> > <seq> <command>'),
verifies every firmware line's XOR checksum and sequence continuity, and reconstructs
every START..STOP session: the F record in force at START (identity bytes, CRC, row
override, transmitted row, channels), and from the W lines the transmitted channels,
normal windows, and replies (code e/s in normal windows) per TX channel.
It does not import or call any HOPDIAG host tool.
Usage: reaudit_rows.py RAW_LOG OUT_CSV
"""
import sys, csv, re
HOP=[[0x0C,0x2A,0x1B,0x39],[0x0F,0x2D,0x1E,0x3D],[0x12,0x31,0x21,0x41],[0x15,0x34,0x24,0x44],[0x18,0x37,0x27,0x47]]
def crc8(bs):
    c=0
    for b in bs:
        c^=b
        for _ in range(8): c=((c<<1)^0x07)&0xFF if c&0x80 else (c<<1)&0xFF
    return c
def main(path,out):
    bad_ck=0; gaps=0; lastseq=None; nlines=0
    F=None; sess=None; sessions=[]; cmds=[]; binds=[]
    for raw in open(path,encoding='latin-1'):
        raw=raw.rstrip('\n')
        if raw.startswith('# '):
            m=re.match(r'# (\S+) > \d+ (.*)\*[0-9A-F]{2}$',raw)
            if m: cmds.append((m.group(1),m.group(2)))
            continue
        sp=raw.split(' ',1)
        if len(sp)!=2 or '*' not in sp[1]: continue
        ts,rec=sp; body,ck=rec.rsplit('*',1)
        x=0
        for ch in body: x^=ord(ch)
        try:
            if x!=int(ck[:2],16): bad_ck+=1; continue
        except ValueError: bad_ck+=1; continue
        p=body.split(','); nlines+=1
        try: seq=int(p[1])
        except: continue
        if lastseq is not None and seq!=(lastseq+1)&0xFFFF: gaps+=1
        lastseq=seq; t=p[0]
        if t=='F':
            F=dict(ts=ts,tour=int(p[2]),ident=int(p[3]),id=(int(p[4],16),int(p[5],16),int(p[6],16)),crc=int(p[7],16),
                   row_derived=int(p[8]),row_ovr=int(p[9]),row_tx=int(p[10]),chans=[int(c) for c in p[11].split('/')])
            if sess is not None:
                if sess['F'] is None: sess['F']=dict(F)
                elif (F['id'],F['row_tx'])!=(sess['F']['id'],sess['F']['row_tx']) and not sess['fchg']:
                    sess['fchg']=ts
        elif t=='B':
            binds.append((ts,p[4],p[5],p[6],p[7],p[8] if len(p)>8 else ''))
        elif t=='K':
            cmd=int(p[3])
            if cmd==9 and int(p[5])==1:   # START accepted
                sess=dict(start=ts,F=None,fchg='',post_change_wlines=0,win=0,rep={},txset=set(),wlines=0,tdo=0,bad_tx=0,lastcmd=cmds[-1][1] if cmds else '')
                sessions.append(sess)
            elif cmd==10 and sess is not None:
                sess['stop']=ts; sess=None
        elif t=='W' and sess is not None and sess['fchg']:
            sess['post_change_wlines']+=1
        elif t=='W' and sess is not None:
            tx=[int(c) for c in p[11].split('/')]; ints=p[13]; code=p[14]
            sess['wlines']+=1
            for i in range(8):
                if ints[i]!='n' or tx[i]==0: continue
                sess['win']+=1; sess['txset'].add(tx[i])
                if code[i] in 'es': sess['rep'][tx[i]]=sess['rep'].get(tx[i],0)+1
                if code[i]=='t': sess['tdo']+=1
    rows=[]
    for i,s in enumerate(sessions):
        f=s['F'] or {}
        idb=f.get('id',(0,0,0)); ch=f.get('chans',[])
        tx_row=f.get('row_tx',-1)
        on=sum(v for k,v in s['rep'].items() if k in ch); off=sum(v for k,v in s['rep'].items() if k not in ch)
        tbl_ok = tx_row in range(5) and ch==HOP[tx_row]  # F lists channels in table order (decimal)
        rows.append(dict(session=i,F_tour=f.get('tour',''),start=s['start'],stop=s.get('stop',''),
            id='%02X %02X %02X'%idb,crc_logged='%02X'%f.get('crc',0),crc_calc='%02X'%crc8([0x55,*idb]),
            sum_full=sum(idb),sum8=sum(idb)&0xFF,row_sum8=(sum(idb)&0xFF)%5,row_firmware_derived=f.get('row_derived',''),
            row_ovr=f.get('row_ovr',''),row_tx=tx_row,F_chans='/'.join(map(str,ch)),F_chans_match_table=tbl_ok,
            W_tx_set='/'.join(map(str,sorted(s['txset']))),W_tx_subset_of_F=s['txset']<=set(ch),
            windows=s['win'],replies=on+off,replies_on_row=on,replies_off_row=off,
            F_changed_in_session_at=s['fchg'],W_lines_after_change_not_counted=s['post_change_wlines'],replies_by_ch=';'.join('%d:%d'%kv for kv in sorted(s['rep'].items())),tx_timeouts=s['tdo'],wlines=s['wlines']))
    with open(out,'w',newline='') as fo:
        w=csv.DictWriter(fo,fieldnames=list(rows[0].keys()) if rows else ['session']); w.writeheader(); w.writerows(rows)
    with open(out+'.binds.csv','w') as fo:
        fo.write('utc,id0,id2,event,cycles,id1\n')
        for b in binds: fo.write(','.join(b)+'\n')
    print(f'{path}: lines={nlines} bad_checksum={bad_ck} seq_gaps={gaps} sessions={len(rows)} binds={len(binds)}')
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
