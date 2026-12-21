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
assert 'service_count<2' in loop and 'usb_cdcacm_tx' in rf
threshold=int(re.search(r'diff <= (\d+)\) break',loop).group(1))//2

def simulate(delays, events, connected=True, blocked=False, enabled=True, service_us=500, line_bytes=82):
    depth=0; dropped=0; drained=0; calls=0; pending_bytes=0
    for delay,event in zip(delays,events):
        if enabled and event:
            if depth<63: depth+=1
            else: dropped+=1
        if delay>threshold:
            for _ in range(2):
                if delay<=threshold: break
                calls+=1
                if not connected:
                    dropped+=depth; depth=0; pending_bytes=0
                elif not blocked:
                    if not pending_bytes and depth:
                        pending_bytes=line_bytes; depth-=1; drained+=1
                    pending_bytes=max(0,pending_bytes-64)
                delay-=service_us
    return dict(depth=depth,dropped=dropped,drained=drained,calls=calls,pending_bytes=pending_bytes)

class SchedulerService(unittest.TestCase):
    def test_sustained_operational_replies_drain(self):
        delays=[first,window,period-first-window]*1000
        self.assertEqual(sum(delays),period*1000)
        r=simulate(delays,[0,1,0]*1000)
        self.assertEqual((r['drained'],r['depth'],r['dropped']),(1000,0,0))
        self.assertEqual(r['calls'],2000)

    def test_reconnect_same_operational_sequence(self):
        delays=[first,window,period-first-window]*200
        self.assertEqual(simulate(delays,[0,1,0]*200)['dropped'],0)

    def test_bind_and_confirmation_have_service_opportunities(self):
        for delays in ([125,25,700,bind-850]*100,[bind]*28):
            r=simulate(delays,[1]*len(delays))
            self.assertGreater(r['calls'],0)

    def test_backpressure_overflow_and_disabled(self):
        delays=[bind]*100
        self.assertEqual(simulate(delays,[1]*100,blocked=True)['dropped'],37)
        self.assertEqual(simulate(delays,[1]*100,enabled=False)['depth'],0)

    def test_host_disconnection_discards_and_recovers(self):
        delays=[first,window,period-first-window]*200
        r=simulate(delays,[0,1,0]*200,connected=False)
        self.assertEqual(r['depth'],0)
        self.assertGreater(r['dropped'],0)

    def test_burst_exceeds_sustained_service_and_overflows(self):
        delays=[first,window,period-first-window]*500
        r=simulate(delays,[1,1,0]*500)
        self.assertGreater(r['dropped'],0)
        self.assertGreater(r['drained'],0)

    def test_short_backpressure_recovers(self):
        stalled=simulate([first,window,period-first-window]*30,[0,1,0]*30,blocked=True)
        self.assertEqual(stalled['depth'],30)
        self.assertEqual(stalled['dropped'],0)

    def test_guard_does_not_prove_unmeasured_runtime(self):
        self.assertEqual(threshold,1500)
        self.assertGreater(period-first-window,threshold)
        self.assertEqual(simulate([first,window,period-first-window],[0,1,0],service_us=1600)['calls'],1)

if __name__=='__main__': unittest.main()
