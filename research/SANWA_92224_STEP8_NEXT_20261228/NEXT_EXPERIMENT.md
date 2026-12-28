# Next experiment after Step 8

**Superseded as a plan.** The comparison below is the record of choosing among three one-bind tests from the Step 8 log alone. It treats multiplier 13 as untried for `0xA5`. Page 25 had already bound that identity on multiplier 13. The path that replaces it is [`PLAN.md`](PLAN.md).

---

Receiver: Sanwa / Airtronics 92224. Capture: `sanwa-Step8-Stick-Bind-to-92224-Test-2026-12-28` (saved 2026-12-28T04:07:48Z). The stick sent four identities. The operator reported a solid light and moving servos for two of them, and neither for the other two.

The question this series is trying to answer is which identities this receiver will bind, and which multiplier and shift have to be offered at bind time. Step 8 did not answer it. One more bind answers more of it than any other single action.

## Measured

The bind packet is 11 bytes. Only one byte, and its checksum byte, changed:

| Part | Identity byte | Check byte | Header | Offered at bind | Operator report |
|---|---|---|---|---|---|
| A, Aero Sport 5 #2 | `0x9B` | `0x5E` | `f4d90acc` | multiplier 13, shift 0 | Light solid, servos followed |
| B, made-up 1 | `0xA5` | `0x60` | `f4a50acc` | multiplier 21, shift 2 | No solid light, no servo movement |
| C, made-up 2 | `0x5B` | `0x9E` | `f4da0acc` | multiplier 13, shift 0 | Light solid, servos followed |
| D, made-up 3 | `0x05` | `0xC0` | `f4a00acc` | multiplier 21, shift 0 | No solid light, no servo movement |

For every one of those packets, identity XOR check equals `0xC5`. The other nine bytes did not change, so any identity byte with that relationship makes the whole packet XOR to 0. The two refusals are not bad checksums.

The second header byte is the identity byte with its bits reversed: `0x9B` → `0xD9`, `0x5B` → `0xDA`, `0xA5` → `0xA5`, `0x05` → `0xA0`. The other three header bytes stayed `f4 __ 0a cc`.

Parts A and C, at the same multiplier and the same shift, produced the same 51 channels and the same 8-byte code on each channel. Their identity bytes differ only in bits 7 and 6 (`0x9B` XOR `0x5B` = `0xC0`). The low six bits are `011011` for both. The other two bytes with those low six bits, which were not sent, are `0x1B` and `0xDB`.

At shift 0, parts A, B and D put the same 8-byte code on the same channel. The code at shift 0 follows the channel, not the identity. Changing the shift changes the code. Shift −1 sends an all-zero code on channel 14. Shift +3 sends an all-zero code on channel 64. The channel count stays 51 either way.

Changing the multiplier changes the channel order. For part A the two orders both start 14, 37 and then split. The same is true for part B. Shift does not change the channel order.

On the two identities that bound, the "wrong" transmission changed the multiplier and the shift together (13/0 to 21/2). The servos stopped, and they moved again when 13/0 was restored. Which of the two changes caused the stop was not separated.

Parts B and D were bound once. The later tries changed multiplier and shift without binding again. A receiver that never showed a solid light was not being offered a new bind.

## Derived

The hopper did not use bits 7 and 6 of the identity byte. That is why part C is the Aero hop again, not a second seed. It does show that a made-up identity can bind: `0x5B` is not the Aero byte, the light went solid, and the servos followed.

`0xA5` and `0x05` are different seeds (low six bits `100101` and `000101`). Both were refused, and both were bound with multiplier 21. `0xA5` was not bound at shift 0. `0x05` was not bound at multiplier 13. Neither refusal says the seed is illegal, and neither says the receiver cannot speak multiplier 21.

`0xA5` is `10xxxxxx`, the same two high bits as the Aero byte `0x9B`. `0x05` is `00xxxxxx`, which has not been accepted or refused on a multiplier-13 bind. A failed multiplier-13 bind of `0x05` would mix "new seed" with "untested high bits". A failed multiplier-13 bind of `0xA5` would not.

## Untested

- Binding `0xA5` or `0x05` at multiplier 13, shift 0.
- Binding `0xA5` at multiplier 21, shift 0. Step 8 used shift 2 for that bind.
- Whether `0x1B` or `0xDB` bind. Those are the two untested high-bit patterns on the Aero seed.
- Whether, after a successful bind, multiplier 21 with shift held at 0 stops the servos.
- Whether, after a successful bind, another shift of multiplier 13 still moves the servos.
- Any identity outside these four seeds.

## Rules still standing

These five are the set that was scored. They are not the only stories that could be told. They are the ones a single bind can separate.

| Rule | What it says |
|---|---|
| H1 | Any low-six seed binds on multiplier 13, shift 0. The high bits are free. This receiver does not bind multiplier 21. |
| H2 | Same, except the two high bits must differ. `0xA5` passes that test. `0x05`, `0x1B` and `0xDB` do not. |
| H3 | Only the Aero seed (`011011`) binds, and the high bits are free. |
| H4 | Only `0x5B` and `0x9B` bind. |
| H5 | `0xA5` selects multiplier 21, so a multiplier-13 bind of it fails. |

The weighting used for the expected-information score, and not claimed as data, is H1 0.50, H2 0.15, H3 0.15, H4 0.10, H5 0.10. H1 is weighted highest because the only successes were multiplier 13, shift 0, and because `0x5B` already showed that a non-Aero byte can bind. The flat prior, every rule at 0.20, is reported beside it.

## Two ways of choosing, and the cost

Cost is counted in binds first. A bind is the operator powering the receiver on in bind and waiting for the light. Twelve seconds of a different hop while that bind is still up is air time and a button, not another bind. A grid of ten rebinds is ten times the human cost of one.

| Experiment | Binds | Information gain, weighted | Worst-case remaining mass | Information gain, flat | Worst-case remaining count |
|---|---|---|---|---|---|
| Rebind `0xA5` at 13 / 0 | 1 | 0.934 bits | 0.65 | 0.971 bits | 3 |
| Rebind `0x1B` at 13 / 0 | 1 | 0.811 bits | 0.75 | 0.971 bits | 3 |
| Rebind `0xA5` at 21 / 0 | 1 | 0.469 bits | 0.90 | 0.722 bits | 4 |
| Rebind all 10 multiplier/shift pairs | 10 | not scored as one shot | finishes one identity only if the next trial cannot change | not scored | not scored |

On a flat prior the first two tests tie, and the worst-case count ties at 3. The weighted score does not tie: `0xA5` at 13 / 0 gains more, and its worse branch is the smaller one (0.65 against 0.75). Multiplier 21 at shift 0 loses on both scores. The ten-bind grid is the minimax choice only if the next trial cannot be changed after the light. It is not the choice when it can.

`0xA5` is still the one to run when the flat scores tie, for a reason outside those five numbers. `0x1B` does not change the six bits the hopper used. It only retests the high bits of a hop that already worked. `0xA5` changes those six bits and keeps the high-bit pattern already accepted. Same human cost.

The 21 / 0 score above gives H5 the whole of its weight as a success at shift 0. If that rule's shift is instead one of five, the chance of a hit is smaller and the gain is worse. It was not given that penalty.

## The test

One bind. Same receiver, prop off, same distance and servos as Step 8.

1. Bind as identity `0xA5`, multiplier 13, shift 0. This has to be a bind, not a data try after a failed bind.
2. If the light never goes solid, stop this session. Do not walk the other shifts.
3. If the light goes solid, the servos have to move on 13 / 0 or the bind does not count.
4. Without powering the receiver off, send about 12 seconds of multiplier 21, shift 0. Press when the servos are still moving. They are expected to stop. Then send 13 / 0 again and press when they move. If they do not come back, the stop was not the multiplier.
5. Still without rebinding, send multiplier 13 at shift 1, then 2, then −1, then +3, about 12 seconds each. Press only if the servos move on that shift. Return to shift 0 between them and require the servos to move again before the next one counts.

Steps 4 and 5 cost no extra bind. They are how the multiplier and the shift get separated. Step 8 changed both at once, and it did the shift walk before the receiver had bound.

## What each result leaves

**Light and servos on `0xA5` at 13 / 0.** H3, H4 and H5 are out. This receiver bound a second seed on multiplier 13, shift 0. The high-bit rule is not out, because `0xA5` has the same high bits as `0x9B`.

Next, two binds, in this order, both at multiplier 13, shift 0:

- `0x1B` (high bits `00`, Aero low six).
- `0xDB` (high bits `11`, Aero low six).

Both bind: the high bits are free. The identities this seed covers are `0x1B`, `0x5B`, `0x9B` and `0xDB`, sent as 13 / 0. Neither binds: the high bits have to differ, so only `0x5B` and `0x9B` on this seed. One of them binds: that pattern is special. No third identity on this seed can split it further.

If step 4 stops the servos, the multiplier alone breaks a bound link. If a later shift in step 5 also moves them, shift 0 is not the only legal code phase. If none of them do, only shift 0 survived.

**No light on `0xA5` at 13 / 0.** H1 and H2 are out for this identity. One more bind, `0xA5` at multiplier 21, shift 0. That bind was not in Step 8.

- Light there: this identity selects multiplier 21, and shift 2 is why Step 8 missed it. Then do steps 4 and 5 with the multipliers swapped, while that bind is up.
- No light there either: one bind at 13 / shift 1, and if that fails one bind at 21 / shift 1. Shift −1 and shift +3 are last, because those are the shifts that already send a zero code on one channel.

Stop when every multiplier and shift this stick generates has been refused at bind for `0xA5`, while the Aero identity still binds. A seed this receiver will not accept, and a hop table the stick builds differently from the receiver, look the same once that list is exhausted. Another trial that uses only these tables cannot separate them.

## Reproduce the scores

```
python3 analysis/score_next.py
```

Compare the printout with `analysis/output/score.txt`.
