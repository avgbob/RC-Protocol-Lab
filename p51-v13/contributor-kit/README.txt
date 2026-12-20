P-51 / V13 GUIDED USB DIAGNOSTIC KIT (Windows, bench only)
============================================================

Start by double-clicking Start-P51-Diagnostic.cmd. It needs Windows Python 3;
pySerial 3.5 is bundled, so no pip install is needed. The launcher detects USB
COM ports, lets you choose one, reads the module's USB output, and never sends a
serial command. No separate capture dongle or receive firmware is needed.

REMOVE THE PROPELLER OR PHYSICALLY DISCONNECT THE MOTORS. Keep the original P-51
stock transmitter OFF throughout every test. Keep your known-good module BIN on
the radio SD card before starting. The diagnostic firmware is for bench use only.

The launcher starts with STOCK_HANDSHAKE. Flash each selected BIN yourself with
the EdgeTX SD-card menu: disconnect module USB first, select 'Flash external
module', choose the displayed BIN, then reconnect USB for capture. Configure the
external module as MULTI / SGF22 / F35 / AETR. Start a new EdgeTX bind with the
aircraft powered on and throttle low. After recording, report LED, beeps, surface
and throttle behavior. The launcher offers Repeat, a recommended next experiment,
or one final ZIP export containing every run and the exact unfiltered USB bytes.
Each run has usb.raw (byte-for-byte USB stream), chunks.jsonl (UTC timestamp,
raw byte offset and length for every read), timestamped.txt and summary.json.

Exact firmware differences (all based on V13; production F35 firmware unchanged):

STOCK_HANDSHAKE: generated/dynamic identity; on the first valid empty A0 reply,
  sends TWO more A0 packets at normal ~15.91 ms cadence before V13's unchanged
  14 A1 packets. Does not listen during A1. This is the first interoperability
  candidate, based on the stock trace; it is not a proven repair.
GENERATED: generated/dynamic identity; original V13 transition to A1 about
  100 us after detecting an empty A0 reply; 14 A1 packets; no A1 receive window.
STOCK_ID: fixed 08 00 14 identity, CRC 8F and hops derived normally; otherwise
  the same transition and 14 A1 packets as GENERATED. It tests identity only.
CONFIRM_LISTEN: generated/dynamic identity, NOT stock identity; same immediate
  A0-to-A1 transition and 14 A1 packets as GENERATED, with a 700 us receive
  window after each A1 and bounded decoding of up to six reply bytes. It changes
  receive behavior, so use it only if the logger recommends it.

All four variants include the same passive USB diagnostic events. The baseline
three builds were retained byte-for-byte. On firmware with no A1 receive window,
absence of A1_REPLY is expected and says nothing about what the aircraft sent.
The launcher explains whether A0 was attempted, an empty ACK was received, A1
was sent, flight state began, and operational replies arrived. FLIGHT_START alone
does not prove a bind: EdgeTX can end bind before an aircraft ACK.

Compatibility: IRX4 Plus / Multi STM32F103CB bootloader target, native USB,
AETR, EdgeTX 'Flash external module'. Each BIN ends in the official Multi binary
signature multi-x00001b81-01030477. Exact SHA-256 values are in SHA256SUMS.txt;
the launcher checks them before every experiment. Builds are under 120,808 bytes.

Recovery: stop the logger; power the aircraft off; disconnect module USB; flash
the known-good original module BIN through EdgeTX 'Flash external module';
power-cycle radio and module. If EdgeTX rejects a diagnostic BIN, do not force
it. Restore the known-good BIN using the same EdgeTX or existing USB module
flashing procedure. Rebind your normal aircraft if needed.

The kit is an offline diagnostic. It does not flash, transmit RF, or upload logs
by itself. The radio/module firmware sends RF only after you flash and run it.
