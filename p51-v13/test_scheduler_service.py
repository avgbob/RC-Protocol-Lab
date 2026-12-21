"""Executable scheduler gate and bounded-queue scenarios from actual delay constants."""
from pathlib import Path
import re
import unittest

root=Path(__file__).resolve().parent
rf=(root/'buildsrc/Multiprotocol/SGF22_nrf24l01.ino').read_text()
loop=(root/'buildsrc/Multiprotocol/Multiprotocol.ino').read_text()
def constant(name):
    return int(re.search(r'^#define\s+'+name+r'\s+(\d+)',rf,re.M).group(1))
period=constant('SGF22_F35_DATA_PERIOD')
bind=constant('SGF22_F35_BIND_PERIOD')
first=constant('F35_FLIGHT_FIRST_POLL_US')
window=constant('F35_RX_WINDOW_US')
threshold=int(re.search(r'if\(diff > (\d+)\) p51_service\(\)',loop).group(1))//2

def simulate(delays, events, connected=True, blocked=False, enabled=True):
    depth=0; dropped=0; drained=0; calls=0
    for delay,event in zip(delays,events):
        if enabled and event:
            if depth<63: depth+=1
            else: dropped+=1
        # A service call has a further cost and is unavailable under backpressure.
        if connected and delay>threshold:
            calls+=1
            if not blocked and depth: depth-=1; drained+=1
    return dict(depth=depth,dropped=dropped,drained=drained,calls=calls)

class SchedulerService(unittest.TestCase):
    def test_sustained_operational_replies_starve(self):
        delays=[first,window,period-first-window]*1000
        self.assertEqual(sum(delays),period*1000)
        r=simulate(delays,[0,1,0]*1000)
        self.assertEqual((r['calls'],r['drained'],r['depth'],r['dropped']),(0,0,63,937))

    def test_reconnect_same_operational_sequence(self):
        delays=[first,window,period-first-window]*200
        self.assertEqual(simulate(delays,[0,1,0]*200)['dropped'],137)

    def test_bind_and_confirmation_have_service_opportunities(self):
        for delays in ([125,25,700,bind-850]*100,[bind]*28):
            r=simulate(delays,[1]*len(delays))
            self.assertGreater(r['calls'],0)

    def test_backpressure_overflow_and_disabled(self):
        delays=[bind]*100
        self.assertEqual(simulate(delays,[1]*100,blocked=True)['dropped'],37)
        self.assertEqual(simulate(delays,[1]*100,enabled=False)['depth'],0)

if __name__=='__main__': unittest.main()
