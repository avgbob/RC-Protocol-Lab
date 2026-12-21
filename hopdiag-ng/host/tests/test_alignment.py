import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'capture_ng'))
from alignment import align

class AlignmentTest(unittest.TestCase):
    def rows(self, n=8, shift=500):
        a=[{'t_us':i*10000,'fingerprint':f'id-{i}'} for i in range(n)]
        b=[{'t_us':x['t_us']+shift,'fingerprint':x['fingerprint']} for x in a]
        return a,b
    def test_unique_offset_and_no_drift_claim(self):
        a,b=self.rows();r=align(a,b)
        self.assertEqual(r['status'],'valid');self.assertEqual(r['offset_us'],500)
        self.assertIsNone(r['drift_ppm']);self.assertEqual(len(r['accepted_anchors']),8)
    def test_repeated_payloads_are_ambiguous(self):
        a,b=self.rows();
        for x in a+b:x['fingerprint']='periodic'
        self.assertEqual(align(a,b)['status'],'ambiguous')
    def test_loss_and_independent_tails(self):
        a,b=self.rows();b.pop(2);a.pop(5)
        self.assertEqual(align(a,b)['offset_us'],500)
    def test_too_few(self):
        a,b=self.rows(2);self.assertEqual(align(a,b)['status'],'insufficient_evidence')
    def test_conflicting_offsets(self):
        a,b=self.rows();b[4]['t_us']+=500
        self.assertEqual(align(a,b)['status'],'ambiguous')
    def test_no_overlap(self):
        a,b=self.rows();b=[{**x,'fingerprint':'other-'+x['fingerprint']} for x in b]
        self.assertNotEqual(align(a,b)['status'],'valid')
    def test_malformed(self):
        a,b=self.rows();a[1]['t_us']=a[0]['t_us']
        self.assertEqual(align(a,b)['status'],'invalid')
    def test_competing_periodic_offset_overrides_unique_anchor_fit(self):
        a,b=self.rows(3)
        for i in range(4):
            a.append({'t_us':100000+i*10000,'fingerprint':'repeat'})
            b.append({'t_us':100500+i*10000,'fingerprint':'repeat'})
        # Repeated packets produce offset aliases every period. A small
        # residual on the three unique anchors alone cannot hide them.
        result=align(a,b)
        self.assertEqual(result['status'],'ambiguous')
        self.assertGreater(len(result['competing_candidates']),1)
    def test_bounded_validity_does_not_claim_long_extrapolation(self):
        a,b=self.rows()
        result=align(a,b)
        self.assertLess(result['validity_interval_us'][1]-result['validity_interval_us'][0],30_000_000)
        self.assertIsNone(result['drift_ppm'])
if __name__=='__main__':unittest.main()
