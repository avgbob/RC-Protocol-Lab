# Path to a module identity

**Status: Unresolved.** Nothing in this file has been run. It replaces the choice in [`NEXT_EXPERIMENT.md`](NEXT_EXPERIMENT.md).

The goal is a rule that turns any four identity bytes into the multiplier and the shift, so a module can use an identity that is not a copy of a captured radio. The hop math is already in the stick. What is missing is which identities this 92224 accepts.

Each step is one bind, or a few seconds of air on a bind that already lit. A dark light ends that identity. The stick does not keep talking.

## Measured on this receiver

From the Step 8 log (`sanwa-Step8-Stick-Bind-to-92224-Test-2026-12-28`):

| Part | Bytes | X | c | Bound as | Light |
|---|---|---|---|---|---|
| A, Aero #2 | `2F 9B 50 33` | `0xD7` | 23 | multiplier 13, shift 0 | Yes, servos followed |
| C | `2F 5B 50 33` | `0x17` | 23 | multiplier 13, shift 0 | Yes, servos followed |
| B | `2F A5 50 33` | `0xE9` | 41 | multiplier 21, shift 2 | No |
| D | `2F 05 50 33` | `0x49` | 9 | multiplier 21, shift 0 | No |

`X` is the XOR of the four bytes. `c = X & 63`. Parts B and D were not bound again. Their later tries were data.

Page 25, as recorded in [mpmv2 6b494da](https://github.com/raphaelcoeffic/mpmv2/commit/6b494daa12d1ae6847764205d005163ef5aec5a3): an identity that is not the Aero's, with the same hop as Aero #2, did bind. `c = 41` with multiplier 13 and shifts 0, 1 and 2 did not. That page binds with the first shift only, so the bind itself was shift 1. This file does not repeat `c = 41`.

## Derived from the three captured radios

The maps in that same sniffer page are rotations of one cycle. The code on each channel is `SANWA_CODE_TABLE[channel - 14 + shift]`.

| Radio | Bytes | X | c | Bit 4 | Bit 6 | Cycle | Shift | Period, ns |
|---|---|---|---|---|---|---|---|---|
| RDS 8000 | `71 EA D5 19` | `0x57` | 23 | 1 | 1 | multiplier 13 | 0 | 23717555 |
| Aero #2 | `2F 9B 50 33` | `0xD7` | 23 | 1 | 1 | multiplier 13 | 0 | 23645085 |
| Aero #1 | `DA C9 51 33` | `0x71` | 49 | 1 | 1 | multiplier 13 | 2 | 23601500 |

Multiplier 21 does not fit any of the three. It is the FCC guess, not a radio they have captured. Every captured radio has bit 4 of `X` set.

The two shift guesses in the page, `(c >> 4) - 1` and `2 * (c >> 5)`, agree exactly where bit 4 is set:

| c | Bit 4 | Shift, both guesses |
|---|---|---|
| 0..15 | 0 | they disagree (−1 against 0) |
| 16..31 | 1 | 0 |
| 32..47 | 0 | they disagree (1 against 2) |
| 48..63 | 1 | 2 |

`c = 23` and `c = 49` sit where the guesses agree. `c = 9` and `c = 41` sit where they disagree, and both have bit 4 clear. A dark `c = 9` or `c = 41` cannot choose between the two shift guesses. A lit Aero #1 can add the second band. A lit `c = 17` or `c = 50` can show the band is not one captured value.

The bytes for every step are recomputed by [`analysis/plan_ids.py`](analysis/plan_ids.py). The printout is [`analysis/output/plan_ids.txt`](analysis/output/plan_ids.txt).

## The rule these steps can leave standing

Call it R. It is a guess until the last step that applies has been run.

- Multiplier is 13.
- `c` in 16..31, shift 0.
- `c` in 48..63, shift 2.
- Any other `c` is refused.
- Only `X` matters. The four bytes may be anything with that `X`.

If a step below fails, R is false and the smaller rule named in that step is what this receiver supports. Multiplier 21 is not chased on this 92224. It needs a captured transmitter that actually hops that way, or another receiver.

## How a step is run

Prop off. Same servos and distance as Step 8. One bind means the receiver is powered on in bind while the stick is sending that identity, that multiplier, that shift, and that period. A light that never comes on is the result. Do not walk other settings on a dark receiver.

After a light, the servos have to move, or the bind does not count. Then, still bound:

- the other multiplier, same shift, about 12 s, servos should stop;
- the other shift (0 if this step used 2, or 2 if it used 0), same multiplier, about 12 s, servos should stop;
- the original pair again, servos should move.

A press only when they move. If the "should stop" burst does not stop them, write that down and do not treat the pair as unique.

## Steps

**0. Separate the knobs, on a bind that already works.** Aero #2, `2F 9B 50 33`, multiplier 13, shift 0, period 23645085. Then the two bursts above. This is the only time Aero #2 is bound in this plan.

If multiplier 21 does not stop the servos, R is already false and this receiver accepts 21 for `c = 23`. Keep going, but every later dark bind is then repeated once at 21 before it is called dark. If shift 2 does not stop them, shift is not unique for `c = 23` and the shift column below is only a first offer.

**1. Second captured class.** Aero #1, `DA C9 51 33`, multiplier 13, shift 2, period 23601500.

- Light. R still stands. The receiver accepts `c = 49`, not only `c = 23`. Go to step 2.
- Dark. Repeat once at period 23645085, the period this receiver has already tracked. Same bytes, multiplier and shift. Light on that repeat means the period was the miss, and step 2 uses 23645085 for the rest. Dark again: this receiver has not accepted the second captured radio. Stop. The module rule for this 92224 is the one page 25 already reached: any bytes whose `c` is 23, sent as multiplier 13, shift 0. Step 5 is the confirmation of that smaller rule, and steps 2, 3 and 4 are not run.

**2. A new `c` in the shift-0 band.** `2F 1D 50 33`, `c = 17`, multiplier 13, shift 0, period 23645085.

- Light. The band is not "only 23". Go to step 3.
- Dark. `c = 23` is not the whole of 16..31. Skip to step 3 anyway: the other band can still be real. If step 3 is also dark, both bands are single captured values. Minting a new `c` has failed. Step 5, with `c` held at 23, is the last thing this receiver can still give. Then stop.

**3. A new `c` in the shift-2 band.** `2F 3E 50 33`, `c = 50`, multiplier 13, shift 2, period 23645085.

- Light. A `c` next to 49 works, so 49 was not a special case. Go to step 4.
- Dark. 48..63 is not uniform. If step 2 lit, the rule shrinks to "16..31 at shift 0, plus the captured `c = 49` at shift 2". Go to step 4 with that written down. If step 2 was also dark, do what step 2 said.

**4. The reject.** `2F 05 50 33`, `c = 9`, bit 4 clear, multiplier 13, shift 0. Step 8 already refused this identity at multiplier 21, shift 0. This is the bind it has not had.

- Dark. Bit 4 clear is still refused, on the multiplier the captured radios use. R's reject side holds. Go to step 5.
- Light. R is false. Bit 4 is not what makes an identity legal. Leave the receiver bound and do the air bursts from "How a step is run". The pair that moves is the class for `c = 9`. The shift guesses disagreed here (−1 against 0), so a moving shift 0 does not by itself pick a formula. Stop generalizing. The goal on this receiver is then "the classes that lit", not R.

**5. The bytes are not the rule.** `01 02 03 51`. Same `X` as the `c = 17` mint (`0x51`), none of the bytes `2F`, `1D`, `50`, `33`. Multiplier 13, shift 0, period 23645085. Run this step against `c = 23` instead if step 2 was dark: any four bytes whose XOR is `0xD7`, none of them the Aero #2 bytes, same multiplier, shift and period as Aero #2.

- Light. The receiver followed `X`, not the captured bytes. If steps 1 through 4 went the way R says, R is the rule and the goal is met. An identity for a module is any four bytes with `c` in 16..31 (shift 0) or 48..63 (shift 2), sent at multiplier 13.
- Dark. Something besides `X` is in the check. The next binds, and only these, change one byte at a time away from the identity that lit in step 2 (or Aero #2, if this step was the `c = 23` version). Repair a different byte so `X` stays the same. The byte that makes the light go out is outside the XOR. When each of the four positions has been moved once, stop. The rule is "`X`, plus that byte".

## Where this ends

| What lit | Rule for this 92224 |
|---|---|
| Steps 1–5 as R predicts | Multiplier 13. Shift 0 for `c` in 16..31. Shift 2 for `c` in 48..63. Anything with bit 4 clear is refused. Any bytes with that `X`. |
| Step 1 dark at both periods | Only `c = 23`, multiplier 13, shift 0. Page 25 already minted one of those. Step 5 confirms the bytes do not matter. Done, for this receiver. |
| Step 2 dark, step 3 lit | Shift-2 band can be minted. Shift-0 band is only `c = 23`, until someone spends another `c` in 16..31. Not R. |
| Step 2 lit, step 3 dark | Shift-0 band can be minted. `c = 49` stays a captured special case. Not R. |
| Both 2 and 3 dark | No new `c`. Captured classes only. |
| Step 4 lights | Bit 4 is not the gate. Keep the classes that lit. Do not extend them by R. |
| Step 5 dark | `X` is not sufficient. The one-byte walk names what else is required, and then stops. |

Multiplier 21 is still untested as a property of a captured radio. None of the three maps is a 21-cycle. A dark bind on this receiver does not say 21 is unused in the protocol. It says this plan will not spend the 92224 on it.
