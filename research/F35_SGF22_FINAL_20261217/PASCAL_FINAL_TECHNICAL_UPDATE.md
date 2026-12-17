Hi Pascal,

Here is where the F35 work ended up. Your suggestion to suppress channels turned out to be the key experiment. Fair warning: I may have gone a little overboard and developed a programmable, computer-controlled protocol experimentation harness for the IRX4 Plus 4-in-1 module. All the RF timing stays on the STM32. The PC only stages configurations and reads checksummed logs. Every test was preregistered before I collected its data, and the motors were physically disconnected throughout.

### 1. Your suppression test

I turned your idea into a "retain-one" test. After the receiver is locked, the module keeps one of the row's four channels and suppresses the other three. Then it measures how long the receiver takes to answer on the kept channel. I ran this on many identities, each under three transmitted orders: table, ascending and descending.

- There is **always** a short dropout, even with the stock order, so "no interruption with the right order" did not hold literally.
- The time to re-find the kept channel depends on where that channel sits in a **fixed internal recovery cycle**. That cycle is the same whatever order the module transmits.
- The cycle depends on the identity, not just the row: identities on the same row recover differently.

### 2. The four recovery permutations

Sort the row's four frequencies ascending and call their ranks 1 to 4. The receiver uses one of four cycles:

| selector | cycle | note |
|---|---|---|
| 0 | 1-3-2-4 | the existing SGF22 table order |
| 1 | 1-4-3-2 | descending |
| 2 | 1-2-3-4 | ascending |
| 3 | 1-4-2-3 | table order reversed |

I first found this pattern post hoc on 10 identities. After that I tested it with declared predictions on:
- 2F 00 3D and 08 00 93;
- 09 00 91, which ruled out `id2 & 3` and `id0 ^ id2` as the selector;
- 08 05 92, which showed the middle byte counts.

### 3. The row uses all three bytes, with 8-bit arithmetic

I added a host-settable hop-row override that changes only the row, with the same address, bind payload and CRC. Then I alternated candidate rows within one bound session. Wrong rows gave 0 replies in every block. The right row gave about 300 replies in 6 s, before and after a throttle step.

| identity | `(id0+id2)%5` | `uint8(id0+id1+id2)%5` | answered on |
|---|---|---|---|
| 08 01 92 | 4 | 0 | **0** |
| 08 01 91 | 3 | 4 | **4** |
| 88 00 92 | 1 (wrapped) / 2 (full width) | 1 | **1** |
| 08 02 F7 | 0 | 1 (full width would be 2) | **1** |

08 02 F7 separates all three candidates: middle byte excluded, three-byte full width, and three-byte with 8-bit wrap. Only the last one fits.

I also ran 08 02 92. It answered on row 1 in two runs, but the first run gave nothing on either row, probably because I mistimed the power cycle. I count it as supporting only, not as evidence on its own.

This also explains the 08 01 92 identity that would not bind in my Dec 9 test firmware. That firmware hopped row 4, and with an override the receiver only answers on row 0. I haven't re-run the old binary, so this is an inference.

### 4. Final algorithm

```c
uint8_t sum = (uint8_t)(id0 + id1 + id2);
uint8_t row = sum % 5;
uint8_t selector = sum & 3;
static const uint8_t order[4][4] = {{0,2,1,3},{0,3,2,1},{0,1,2,3},{0,3,1,2}};
```

The `order` indices point into the row's four channels **sorted ascending, not into the interleaved SGF22 table**. With the existing table: take row `row`, sort a copy, and hop `s[order[selector][0..3]]`. All SGF22 rows are interleaved the same way, so the equivalent table positions are:

| selector | table positions |
|---|---|
| 0 | 0,1,2,3 |
| 1 | 0,3,1,2 |
| 2 | 0,2,1,3 |
| 3 | 0,3,2,1 |

This needs no change to the hop table.

### 5. Agreement with the stock captures

| capture | sum | selector | algorithm gives | captured transmitter |
|---|---|---|---|---|
| TX1 08 00 92 | 0x9A | 2 | 24-39-55-71 | 24-39-55-71 |
| TX2 08 00 B1 | 0xB9 | 1 | 12-57-42-27 | 12-57-42-27 |

Both match. These captures helped shape the mapping, so this is consistency rather than an independent test. Both captures have a middle byte of 00.

### 6. Other products

A census of public XN297Dump captures (by a separate research pass) gives the same family pattern on several products:

| product | match | how established |
|---|---|---|
| FMS T28 | 1423 | timed directly |
| KF700 J20 | 1423 | one channel placed by equal-dwell reconstruction |
| SG F22 | 1324 | one channel placed by equal-dwell reconstruction |
| CX-10 | 1423 | after a dump-tool correction; uses its own frequencies |

WPL, YuXiang and FX do something else. They are outside this family, and I'm not claiming this for every XN297 device. All of these are retrospective comparisons, not predictions.

### 7. Two XN297Dump AUTO-mode bugs

While checking those captures, two defects turned up in the "Channel order:" summary:

1. **Phase-3 timeout doesn't reset `packet_count`** (since 86778c59). A bogus first sample can then reorder the printed channels. The CX-10 TX A order in the code (55,66,71,60) comes from this.
2. **The `time_rf[0]` entry can be left out of the summary** (since 190ebaef).

The proposed fixes are a one-line `packet_count = 0` on the timeout path and a `continue;` after `i=0;`. There is a standalone write-up with reproductions if you'd like it. The raw "Time:" samples are fine; only the summary is affected.

### 8. Limitations and next steps

**Limitations:**
- One aircraft and one receiver.
- The factory transmitter's traversal is directly known for only the two captured identities. For other identities this is the receiver's recovery order.
- I haven't shown that matching the traversal removes dropouts or improves flight, or established per-channel control acceptance.
- Some cases stayed open:
  - 08 00 8F: partial.
  - 08 00 91: unresolved.
  - The selector check on 08 01 91: inconclusive.

**Next steps, if useful:**
- More stock captures, especially any with a nonzero middle byte, would be the real test of the transmitter side.
- I can share the full package: raw logs, preregistrations, the harness source and binaries with hashes, and analysis scripts.

Thanks again for the suppression idea. It changed the whole direction of the investigation.
