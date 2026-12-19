# Capture validation for guided contributor recordings (19 Dec 2026)

> Superseded in part: the behaviour is now fixed by the versioned specification `CAPTURE_CHECK_SPEC.md` (2.1.0), with
> Python and JavaScript implementations and shared golden vectors. This note keeps the development history of the
> rules and the first measurement.

`host/hdcoll/capture_check.py` judges each finished recording of a guided step, so a contributor learns before
finishing whether a step has to be recorded again, and how. It is separate from protocol identification: it reads no
protocol database, and an unfamiliar protocol is judged by the same rules as the F35.

## Two axes, four verdicts

- **Integrity:** a capture format the importers read, at most 5 % unreadable packet lines, at least 30 packets (none
  needed for "transmitter off, aircraft on"), whether the file ends mid-line.
- **Information:** does the recording answer its step's question, given the steps already accepted in the session?

| Step | Question | Fails as |
|---|---|---|
| Transmitter alone | what the transmitter sends with nothing answering | contradictory if the frames are the bound link's (aircraft already on) |
| Bind | a change of emitter identity (searching, then bound) | insufficient: begun after the bind ("started too late"), or never bound |
| Rest | neutral frames, timing, channels; controls untouched | contradictory if two or more bytes hold several values; instrument-limited on one channel, or with a channel-scanning tool's irregular intervals; insufficient with too few channels or intervals |
| One control | a byte that holds a second value within the recording | insufficient if nothing moved; contradictory if the same bytes moved as for another control |
| Switches | as one control | insufficient if nothing changed |
| Aircraft alone | does the aircraft transmit alone | contradictory if the transmitter's link is still on air |
| Any step | a new observation from this transmitter | contradictory if it repeats an accepted recording, or holds only another emitter's packets |

**Verdicts:** valid; insufficient (repeat as instructed); contradictory (repeat, doing something different);
instrument-limited (the tool in this mode cannot answer it; repeating the same way would not help, so no repeat is
required; an optional instruction is given only where a practical change exists, e.g. XN297Dump sub-protocol AUTO).
Each non-valid verdict carries exactly one plain instruction, with no RF terms.

**Protocol-free measures:** the emitter identity is the address the capture tool printed, or else the frame length.
Identities of different kinds are never compared. Byte analysis uses the frames of the most common length from the main
identity. Bytes that change without any control are excluded: counters (changing on most frames, or stepping by a
constant through at least 6 values over at least 8 runs), and bytes fixed one-to-one by the channel on at least 3
channels. A value is "held" if it occurs in at least 5 frames.

## Measurement (`tools/eval_capture_check.py`, `results/capture_check_20261219.json`)

25 cases. Real F35 recordings make up a guided session whose context grows with each accepted step. Degraded,
mislabelled or uninformative copies are each judged against that context: held control bytes, a bind with its start
removed, A0-only bind, the same file twice, another transmitter's link, the second half of the throttle recording
labelled steering, 20-line truncation, garbling, a notes file, transmitter left on, aircraft already on, a mid-line cut,
and a rest step with movement. Four further sessions use transmitters that are not the F35 (SGF22-family dumps with
12-byte frames on four channels, an 8-channel recording, the F35 transmitter in AUTO mode, an empty "aircraft alone"
recording).

Result: 25 / 25 verdicts as expected; 12 / 12 useful recordings accepted, 13 / 13 insufficient ones rejected.

**These are development cases, not held-out evidence.** The first run gave 20 / 24 (2 useful rejected, 1 insufficient
accepted). Changes made after seeing it:

1. Byte analysis on the modal frame length. Zero- and one-byte side frames had emptied every byte position.
2. Movement is judged within the recording. A comparison with the rest file showed a byte offset between days, not a control.
3. Two expected labels were corrected from the files' contents, which the earlier, flawed survey had misread. 024638
   moves bytes 1, 2, 3 and 5, so it no longer serves as the "not moved" case (033809, every byte constant, replaced it).
   145444 moves bytes 3–6, so it is not a rest recording; it became the "rest with movement" case. 032949 is the rest
   recording.
4. A channel-scanning tool's irregular intervals are an instrument limit, not a reason to repeat.
5. Counters with resent packets and channel-index bytes are recognised. Both came from the SGF22-family recordings,
   which the F35 does not show, and both rules were tightened once they swallowed real control bytes (control bytes
   make a few back-and-forth runs).
6. Channel coverage counts only the transmitter's own frames.

An independent set (for example from Grok or Antigravity, written without seeing the rules) is needed before these
numbers are quoted as validation. The P-51 is not used.

## Where it runs

On a recording as soon as it ends: `capture_check.check(text, step, control, context)`. It is not yet attached to
sniffer_web; `docs/upstream/MPM_BENCH_REUSE.md` describes the integration options.
