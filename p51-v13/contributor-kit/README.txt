P51 CONFIGURABLE DIAGNOSTIC KIT - bench procedure

One firmware image contains all nine experiments. Set external module to
MULTI / SGF22 / F35 / AETR. EdgeTX receiver number RX00-08 selects:
RX00 080014, 14 A1, no listen, V13 timing
RX01 090013, 14 A1, no listen, V13 timing
RX02 090013, 28 A1, no listen, V13 timing
RX03 090013, 28 A1, listen, V13 timing
RX04 090013, 28 A1, listen, stock-grid timing
RX05 41000F, 14 A1, no listen, V13 timing
RX06 41000F, 28 A1, listen, stock-grid timing
RX07 090013, operational-only reconnect
RX08 080014, operational-only reconnect

EdgeTX option 0 enables diagnostic event recording; option 1 disables it.
The option can be changed without reflashing, independently of RX number.
Logging off produces no RF event records; retain aircraft observations and an
external RF capture for those trials.

Run Start-P51-Diagnostic.cmd. It opens USB before displaying the aircraft
power-on and bind instruction, then reads continuously. It sends no serial
commands. usb.raw holds exact bytes; chunks.jsonl records host arrival time;
events.jsonl separates host_arrival_utc from firmware_tick_us. LOG_OVERFLOW,
sequence gaps, malformed lines and echo mismatches make the result partial.
TX requests and completions are distinct. A1_TX_TIMEOUT invalidates a
negative binding inference. A1_REPLY preserves all six raw payload bytes.

RX01 and RX02 require separate bind and operational-entry attempts. Do not
extend one 14-packet attempt to 28 packets. After any bind attempt, treat the
receiver's stored identity as unknown. Use RX07/RX08 in separate power-cycle
reconnect tests. A failed bind does not establish that storage was unchanged.

Controlled hardware A/B validation (operator-run only):
1. Remove propeller or disconnect motors. Keep stock transmitter off.
2. Record exact firmware SHA-256, aircraft power-cycle state, RX number,
   option, host recorder version, and external RF recorder setup.
3. Alternate option 0 and option 1 at the SAME RX number in ABBA order.
   Use a fresh aircraft power cycle and separate bind attempt each time.
4. Capture external RF concurrently. Compare A0/A1 counts, inter-packet
   timing, responses and operational-entry outcome. Export all raw data.
5. Reject runs with buffer overflow, sequence gaps, corrupt lines or USB
   errors. Compare LOG_METRICS overhead with scheduler margin. Hardware
   equivalence requires these paired trials; mocked tests do not prove it.

This kit does not flash or transmit RF by itself. Restore the known-good
module firmware after testing. A novel identity may replace the stored one.
