"""Executable scheduler gate and bounded-queue scenarios from actual delay constants."""
from pathlib import Path
from collections import deque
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

def simulate(delays, events, connected=True, blocked=False, enabled=True, service_us=500,
             line_bytes=82, metrics=False, accept_limit=64, initial_queue=(), initial_pending=0):
    """Mirror one-record-at-a-time p51_service, including partial USB writes."""
    queue=deque(initial_queue); dropped=0; drained=0; calls=0; pending=initial_pending; accepted=0
    generated_metrics=0; elapsed=0; last_metrics=0; min_margin=10**9
    for delay,event in zip(delays,events):
        scheduled_delay=delay
        if enabled:
            sizes = [line_bytes]*event if isinstance(event,int) else event
            for size in sizes:
                if len(queue)<63: queue.append(size)
                else: dropped+=1
        if delay>threshold:
            for _ in range(2):
                if delay<=threshold: break
                calls+=1
                if not connected:
                    dropped+=len(queue); queue.clear(); pending=0
                else:
                    if not pending:
                        if queue:
                            pending=queue.popleft(); drained+=1
                        elif metrics and enabled and elapsed-last_metrics>=1_000_000:
                            pending=82; generated_metrics+=1; last_metrics=elapsed
                    sent=0 if blocked else min(64,accept_limit,pending)
                    pending-=sent; accepted+=sent
                delay-=service_us
                min_margin=min(min_margin,delay)
        elapsed+=scheduled_delay
    return dict(depth=len(queue),queued_bytes=sum(queue),dropped=dropped,drained=drained,calls=calls,
                pending_bytes=pending,accepted_bytes=accepted,metrics=generated_metrics,
                min_margin_us=min_margin if calls else None)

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
        self.assertEqual(simulate(delays,[1]*100,blocked=True)['dropped'],36)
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
        self.assertEqual(stalled['depth'],29)
        self.assertEqual(stalled['pending_bytes'],82)
        self.assertEqual(stalled['dropped'],0)

    def test_guard_does_not_prove_unmeasured_runtime(self):
        self.assertEqual(threshold,1500)
        self.assertGreater(period-first-window,threshold)
        self.assertEqual(simulate([first,window,period-first-window],[0,1,0],service_us=1600)['calls'],1)

    def test_mixed_lengths_and_partial_endpoint_writes(self):
        delays=[first,window,period-first-window]*100
        events=[]
        for i in range(100): events.extend(([],[32,82] if i%10==0 else [48],[]))
        expected=90*48+10*(32+82)
        r=simulate(delays,events,accept_limit=32)
        self.assertEqual(r['accepted_bytes']+r['queued_bytes']+r['pending_bytes'],expected)
        self.assertGreater(r['depth'],0)
        self.assertEqual(r['dropped'],0)

    def test_periodic_metrics_only_when_queue_is_empty(self):
        delays=[first,window,period-first-window]*800
        quiet=simulate(delays,[0]*len(delays),metrics=True)
        self.assertGreaterEqual(quiet['metrics'],3)
        self.assertEqual(quiet['dropped'],0)
        busy=simulate(delays,[0,1,0]*800,metrics=True)
        self.assertEqual(busy['metrics'],0)

    def test_temporary_backpressure_then_recovery(self):
        delayed=[first,window,period-first-window]*60
        stalled=simulate(delayed,[0,1,0]*60,blocked=True)
        self.assertEqual(stalled['dropped'],0)
        # Subsequent quiet service opportunities drain a preserved backlog.
        recovered=simulate([period-first-window]*120,[0]*120,
                           initial_queue=[82]*stalled['depth'],initial_pending=stalled['pending_bytes'])
        self.assertEqual(recovered['depth'],0)
        self.assertEqual(recovered['pending_bytes'],0)
        self.assertEqual(recovered['accepted_bytes'],60*82)
        self.assertEqual(stalled['depth']+int(stalled['pending_bytes']>0),60)

    def test_maximum_record_rate_is_one_per_packet(self):
        slots=1000
        r=simulate([first,window,period-first-window]*slots,[0,1,0]*slots)
        self.assertEqual((r['drained'],r['accepted_bytes'],r['depth'],r['dropped']),
                         (slots,82*slots,0,0))
        self.assertEqual(r['min_margin_us'],period-first-window-2*500)

if __name__=='__main__': unittest.main()
