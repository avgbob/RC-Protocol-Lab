"""Replay pinned recorder words against V13 XN297 enhanced framing. No RF access."""
import collections
import hashlib
import json
import subprocess
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
DUET = 'dc56677c30e2347521e3fee79bf53c3c4a317fd1:research/DUET_P51_20261220/original/data/timelines/'
FIX = '63c8ff0a5a84cc9e3244033c80766387421e1546:hopdiag-ng/tests/fixtures/c1_hw_20261219/'
NAMES = ('P050-20261220-042747','P051-20261220-053251','P052-20261220-071813','P51-R1-20261220-100101','P51-R2-20261220-105630')
BITS = [1,1,1,0,0,0,1]
while len(BITS) < 256:
    BITS.append(BITS[-7] ^ BITS[-3])
MASK = int(''.join(map(str,BITS)), 2)

def get(spec):
    return subprocess.check_output(['git','-C',str(LAB),'show',spec])

def crcword(word, stop):
    crc = 65535
    for j in range(255, stop-1, -1):
        crc = ((crc << 1) & 65535) ^ (0x1021 if (crc >> 15) ^ ((word >> j) & 1) else 0)
    return crc ^ 65535

def reverse_byte(x):
    return int(f'{x:08b}'[::-1], 2)

def decode(line):
    tag, ts, channel, h, *_ = line.split()
    assert tag == b'@raw' and len(h) == 64
    raw = int(h, 16)
    word = raw ^ MASK
    length = (word >> 209) & 127
    stop = 206 - 8*length
    assert stop >= 16
    crc = (word >> (stop-16)) & 65535
    calc = crcword(word, stop)
    payload = bytes(reverse_byte((word >> (198-8*i)) & 255) for i in range(length))
    return {'raw_word':h.decode(),'timestamp_us':int(ts),'channel':int(channel),
            'address':(word >> 216).to_bytes(5,'little').hex(),'length':length,
            'pid':(word >> 207)&3,'no_ack':(word >> 206)&1,
            'payload':payload.hex(),'crc':f'{crc:04x}','crc_calculated':f'{calc:04x}',
            'crc_valid':crc==calc,'word':word,'stop':stop}

def generate(address, payload, pid, no_ack=0):
    """Bit-equivalent extraction of XN297_WriteEnhancedPayload for 5-byte address."""
    data = bytes.fromhex(payload)
    length = len(data)
    stop = 206 - 8*length
    word = int.from_bytes(bytes.fromhex(address),'little') << 216
    word |= length << 209 | pid << 207 | no_ack << 206
    for i, byte in enumerate(data):
        word |= reverse_byte(byte) << (198-8*i)
    word |= crcword(word, stop) << (stop-16)
    return word ^ MASK, stop

def main():
    results=[]
    for name in NAMES:
        rows=[json.loads(x) for x in get(DUET+name+'.events.jsonl').splitlines()]
        wanted=[(i,r) for i,r in enumerate(rows) if r['cls'] in ('A0','A1','CONFIRM_5X')]
        sums={x.split()[-1].split('/')[-1]:x.split()[0] for x in get(FIX+name+'/SHA256SUMS.txt').decode().splitlines()}
        cache={}
        for i,r in wanted:
            cap=r['cap']
            if cap not in cache:
                source=get(FIX+name+'/captures/'+cap+'.lines')
                assert hashlib.sha256(source).hexdigest()==sums[cap+'.lines']
                cache[cap]=source.splitlines()
            packet=decode(cache[cap][r['line']])
            assert packet['crc_valid']
            assert [packet[k] for k in ('timestamp_us','channel','address','length','payload','pid')]==[r[k] for k in ('t_dev','ch','addr','len','payload','pid')]
            gen,stop=generate(packet['address'],packet['payload'],packet['pid'],packet['no_ack'])
            same=((gen ^ int(packet['raw_word'],16)) >> (stop-16))==0
            assert same
            results.append({k:packet[k] for k in ('raw_word','timestamp_us','channel','address','length','pid','no_ack','payload','crc','crc_calculated','crc_valid')} | {
                'session':name,'capture':cap,'line_zero_based':r['line'],'class':r['cls'],
                'prev':rows[i-1]['cls'] if i else None,'next':rows[i+1]['cls'] if i+1<len(rows) else None,
                'prev_delta_us':r['t_dev']-rows[i-1]['t_dev'] if i and rows[i-1]['cap']==cap else None,
                'next_delta_us':rows[i+1]['t_dev']-r['t_dev'] if i+1<len(rows) and rows[i+1]['cap']==cap else None,
                'v13_rf_prefix_equal':same,'raw_prefix_bits':256-(stop-16)})
    generated={}
    for ident in ('0800b1','080014','41000f'):
        for kind,payload in (('A0','a0090b8100'+ident),('A1','a100000000'+ident)):
            generated[ident+'_'+kind]=[]
            for pid in range(4):
                raw,stop=generate('c7953cbba5',payload,pid)
                generated[ident+'_'+kind].append({'pid':pid,'no_ack':0,'raw_prefix':f'{raw:064x}'[:(256-(stop-16)+3)//4], 'prefix_bits':256-(stop-16)})
    summary={str(k):v for k,v in collections.Counter((r['session'],r['class']) for r in results).items()}
    output={'source_commits':{'fixtures':FIX.split(':')[0],'forensics':DUET.split(':')[0]},'summary':summary,'generated':generated,'frames':results}
    print(json.dumps(output,indent=2))

if __name__=='__main__':
    main()
