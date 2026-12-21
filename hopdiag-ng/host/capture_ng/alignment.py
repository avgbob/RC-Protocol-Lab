"""Conservative offline alignment of independently clocked packet observations.

Protocol decoding belongs to callers. This module accepts validated fingerprints only.
"""
from collections import Counter, defaultdict
from statistics import median

VERSION = 'hdng-alignment/1'
MAX_OBSERVATIONS = 4096
MAX_CANDIDATE_PAIRS = 20000


def align(left, right, *, timestamp_error_us=10, tolerance_us=100, max_valid_us=1_000_000):
    """Return an interval-bounded offset result; do not extrapolate a drift fit."""
    base = dict(format=VERSION, algorithm='unique-fingerprint-offset/1', status='invalid',
                reason='', clock_domains=['receiver-1', 'receiver-2'], offset_us=None,
                offset_uncertainty_us=None, drift_ppm=None, drift_uncertainty_ppm=None,
                accepted_anchors=[], rejected_anchors=[], competing_candidates=[],
                observation_interval_us=None, validity_interval_us=None,
                assumptions=['timestamps are independently monotone within each receiver',
                             'fingerprints come from validated protocol decoding'])
    if not isinstance(left, list) or not isinstance(right, list) or len(left)>MAX_OBSERVATIONS or len(right)>MAX_OBSERVATIONS:
        return {**base, 'reason':'invalid or oversized observations'}
    if timestamp_error_us <= 0 or tolerance_us <= 0:
        return {**base, 'reason':'invalid timing bounds'}
    try:
        for side in (left,right):
            if any(not isinstance(x['t_us'],int) or not isinstance(x['fingerprint'],str) or not x['fingerprint'] for x in side):
                raise ValueError()
            if any(side[i]['t_us'] >= side[i+1]['t_us'] for i in range(len(side)-1)):
                raise ValueError()
    except (KeyError,TypeError,ValueError):
        return {**base, 'reason':'malformed or nonmonotone observations'}
    if not left or not right:
        return {**base,'status':'insufficient_evidence','reason':'one receiver has no observations'}
    a=defaultdict(list);b=defaultdict(list)
    for i,x in enumerate(left):a[x['fingerprint']].append((i,x['t_us']))
    for i,x in enumerate(right):b[x['fingerprint']].append((i,x['t_us']))
    common=a.keys() & b.keys()
    unique=sorted((a[k][0][0],b[k][0][0],a[k][0][1],b[k][0][1],k) for k in common if len(a[k])==len(b[k])==1)
    repeated=sum(1 for k in common if len(a[k])>1 or len(b[k])>1)
    candidate_count=sum(len(a[k])*len(b[k]) for k in common)
    result={**base,'candidate_anchors':candidate_count,
            'rejected_anchors':[{'reason':'repeated_fingerprint','count':repeated}] if repeated else []}
    if candidate_count > MAX_CANDIDATE_PAIRS:
        return {**result,'status':'ambiguous','reason':'too many competing packet correspondences'}
    bins=Counter((y-x)//tolerance_us for k in common for _,x in a[k] for _,y in b[k])
    result['competing_candidates']=[{'offset_bin_us':q*tolerance_us,'pair_count':n}
                                     for q,n in sorted(bins.items(), key=lambda z:(-z[1],z[0]))[:32]]
    if len(unique)<3:
        return {**result,'status':'ambiguous' if repeated else 'insufficient_evidence',
                'reason':'fewer than three independently unique shared fingerprints'}
    if any(unique[i][1]>=unique[i+1][1] for i in range(len(unique)-1)):
        return {**result,'status':'ambiguous','reason':'unique anchors disagree on order'}
    offsets=[y-x for _,_,x,y,_ in unique]; center=median(offsets)
    residuals=[abs(v-center) for v in offsets]
    result.update(accepted_anchors=[{'left_index':i,'right_index':j,'fingerprint':k,'offset_us':y-x} for i,j,x,y,k in unique],
                  unique_anchor_offsets=[{'offset_us':v,'anchor_count':n} for v,n in sorted(Counter(offsets).items())],
                  residual_us={'max':max(residuals),'median':median(residuals)},
                  observation_interval_us=[unique[0][2],unique[-1][2]])
    if max(residuals)>tolerance_us:
        return {**result,'status':'ambiguous','reason':'unique anchors disagree beyond timing tolerance'}
    primary=center//tolerance_us
    if any(n>=len(unique) and abs(q-primary)>1 for q,n in bins.items()):
        return {**result,'status':'ambiguous','reason':'competing offset has comparable packet support'}
    span=unique[-1][2]-unique[0][2]
    if span<=0:
        return {**result,'status':'insufficient_evidence','reason':'no measured observation span'}
    uncertainty=2*timestamp_error_us+max(residuals)
    if uncertainty>tolerance_us:
        return {**result,'status':'insufficient_evidence','reason':'offset uncertainty exceeds tolerance'}
    # An offset supported by a short window is not evidence of a stable drift.
    result.update(status='valid',reason='unique ordered anchors within timing bound',offset_us=center,
                  offset_uncertainty_us=uncertainty,
                  validity_interval_us=[unique[0][2],min(unique[-1][2],unique[0][2]+max_valid_us)])
    return result
