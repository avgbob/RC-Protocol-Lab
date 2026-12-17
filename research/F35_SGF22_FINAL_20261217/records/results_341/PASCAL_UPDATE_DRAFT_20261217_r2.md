<!-- DRAFT for the PR #1231 thread. Not posted. Review before use; PR and branches unchanged. -->

Update on the single-channel suppression test you proposed, plus follow-ups. All results are bench measurements on one
aircraft with the motors disconnected, using a diagnostic build. Nothing in the PR has changed.

**Setup**
- Diagnostic firmware on an IRX4 Plus, USB-controlled from a PC.
- All RF timing runs on the STM32. The SEND-to-SEND deviation was logged per slot and audited for every trial.
- Unit of analysis = round. Comparisons were preregistered before each block, and inconclusive results are reported as
  such.

**1. Your suppression test (keep 1 of 4 channels)**
- Cutting to one channel always causes a short dropout, even with the stock order.
- The receiver then re-finds the kept channel by stepping about one channel per tour along a fixed, identity-specific
  cycle.
- That cycle is the same whether we transmit ascending, descending or table order. So the receiver has its own recovery
  order; it does not follow the transmitted one.
- The order is per identity, not per row: same-row pairs (B1/8E, 92/97) use different cycles.

**2. Correspondence with the factory transmitters.** For the two stock captures (TX1 08 00 92 ascending, TX2 08 00 B1
descending), the receiver's recovery cycle equals the captured transmitter traversal, including direction. That
equivalence is verified on those two identities only.

**3. Candidate rule** (exploratory, then tested prospectively)
- **Row:** see the addendum: the receiver uses the three-byte sum. (id0 + id2) % 5 matches only when id1 = 00.
- **Order:** `v = (id0 + id1 + id2) & 3`, applied to the row's channels sorted by frequency (ranks 1-4):
  - v = 0 → 1-3-2-4 (the current table order)
  - v = 1 → 1-4-3-2 (descending)
  - v = 2 → 1-2-3-4 (ascending)
  - v = 3 → 1-4-2-3 (table order reversed)
- **Where it came from:** found on 10 identities with id1 = 0.
- **Prospective checks**, each preregistered and all consistent:
  - 2F 00 3D, which separates sum from id2 and xor selectors;
  - 08 00 93, a new residue class: 10 of 12 transitions, 0 mismatches;
  - 09 00 91: sum preferred over xor 10:1 rounds and over id2 10:1 (Holm p < 0.01);
  - 08 05 92, which tests whether id1 enters the selector: the id1-included cycle beats ascending in 9 of 9 rounds
    (p 0.004).
- **Row 1-3 screening:** 08 00 94, 95, 90 and 96 match. 08 00 8F is partially supported (only one transition direction
  tested), and 08 00 91 is unresolved.

**4. Other findings**
- Telemetry comes back only on the channel the receiver is parked on; no off-anchor replies.
- Control-payload content had no detectable effect on telemetry.
- Some RF channels are weaker than others (2415-2421 and 2449-2452 MHz give roughly 0.45-0.65 reply rates vs about 0.8
  elsewhere). This tracks the physical channel, not its position in the hop order.
- While it hears nothing, the receiver keeps stepping on its own clock: 1 step after about 50-100 ms of silence, 2 after
  85-150 ms, 3 after 130-175 ms. Those numbers are descriptive only, because our frozen-gap test lost the first
  post-gap packet (a radio wake-up issue in the diagnostic build). An earlier "one step per tour at 64 ms" statement
  from the same artefact is withdrawn.

**What this means for the protocol (suggestion, for your judgement)**
- Transmitting the order given by the rule would match the stock transmitters on both captured identities. It would
  presumably also avoid the recovery dropouts for other IDs.
- Rows 0 and 4 are the best supported. Rows 1-3 rest on screening plus a few targeted tests.

**Still open**
- Control acceptance per channel (needs servo-output measurement).
- More stock transmitter captures, the only direct check of factory traversal for other IDs.

Logs, declarations and analysis scripts are available if useful.


---

**Addendum (same day, 3.4.1 diagnostic build, bench): the middle byte and overflow**

- **Row rule.** A diagnostic row override let us send the same identity and address on different rows within one
  binding. The receiver listened on **(id0 + id1 + id2) % 5**, not (id0 + id2) % 5:
  - 08 02 92 used row 1;
  - 08 01 92 used row 0;
  - 08 01 91 used row 4.

  The (id0 + id2) row was silent each time, and all four bind attempts were acknowledged.
- **Overflow.** 88 00 92 used row 1, so the sum wraps to 8 bits, which matches the current carry-corrected
  calculation. The full-width sum's row was silent.
- **Earlier 08 01 92 failure.** It is reproduced by sending that identity on row 4: the bind is acknowledged, then
  there is no telemetry. That points to the hop row rather than rejection of a nonzero middle byte.
- **Throttle.** Telemetry also starts before any throttle input.
- **Not yet tested:** overflow combined with a nonzero middle byte; the traversal selector with a nonzero middle byte
  beyond 08 05 92; per-channel control acceptance.
- **Suggestion:** if MULTI generates nonzero middle bytes, use the three-byte sum for both row and order. Otherwise,
  keeping id1 = 00 avoids the question.
