# STOCK_HANDSHAKE versus GENERATED audit

## Scope and evidence

This is a source and binary audit only. No firmware was changed or rebuilt. The requested `INVENTORY.md` was not present in the workspace, so repository inventory claims are limited to the files actually available. `P51_CLOSING_ADDENDUM.md` is available under the preserved Duet forensic tree and is treated as research evidence, not as implementation instructions.

The STOCK_HANDSHAKE artifact is `P51_V13_STOCK_HANDSHAKE_AETR.bin`, SHA-256 `ea2547ea0f10b2e1b592fc462b6cb9f80f353adb0a2e0f5ae51d98d7e915efd9`, 60,116 bytes. Its manifest identifies V13 commit `6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3`, board recipe `multi4in1:STM32F1:multistm32f103cb:debug_option=native`, and a diagnostic image. No STOCK_HANDSHAKE source was supplied. The source below is the isolated P51 implementation staged from V13 commit `0030585a9302fcad39c986c70af89b88bbd3eb58`.

## Intended change versus implementation

The staged implementation does all of the following in its P51-only path.

* It calls `F35_initialize_identity()`, retaining dynamically generated identity construction.
* It accepts an enhanced payload only when `P51_read(..., 0)` returns length zero.
* It changes `Acquire` to `Tail` and schedules exactly two additional A0 transmissions.
* It changes `Tail` to `Confirm` only after the second tail listen completes.
* It sends 14 A1 opportunities, then calls `F35_start_flight()`.

The implementation does not prove that this is the complete STOCK_HANDSHAKE sequence because the stock source is absent and the binary alone cannot expose all scheduler intent.

## Exact scheduled callback timeline

The callback scheduler doubles each returned microsecond delay into the 0.5 µs timer domain and adds it to the existing compare value. Therefore the following is the ideal scheduled timeline, with `T0` equal to the scheduled start of the first A0 and `d` equal to the first successful TX-done poll. `d` is one of 125, 150, ..., 600 µs.

| Event | Scheduled time |
|---|---:|
| A0 write | `T0` |
| TX-done poll | `T0 + d` |
| RX listen check | `T0 + d + 700` |
| next callback after no ACK | `T0 + 15,917` |
| first extra A0 | `T0 + 15,917` |
| second extra A0 | `T0 + 31,834` |
| first A1 | `T0 + 47,751` |
| A1 #n | `T0 + 47,751 + (n-1)·15,917` |
| flight transition | after A1 #14, at `T0 + 47,751 + 13·15,917` |

The key result is that the first A1 is one complete bind interval after the final additional A0. It is not the approximately 1 ms handoff used by V13. This follows because the listen callback returns `period - elapsed`, where `period=15,917` and `elapsed=d+700`, restoring the next callback to the slot grid. `End_Bind()` can cap `bind_counter` at 2. The P51 path treats that as operator cancellation or bind termination before the next state boundary, powers down, calls `BIND_DONE`, and does not infer success from it.

The scheduler can run a callback late if code exceeds its compare deadline. `Update_All()` is only serviced while at least 900 µs remain, so it cannot normally execute inside the 25, 700, or state-transition intervals. A late diagnostic print or interrupt can still make an observed callback late. The source timing above is scheduled timing, not RF edge timing. Radio startup, PLL lock, and air-frame completion are hardware intervals outside this arithmetic.

## Invariant audit

| Invariant | Result | Evidence and qualification |
|---|---|---|
| Dynamic identity unchanged | Confirmed in P51 source | `p51::init()` calls `F35_initialize_identity()` directly. No fixed P51 identity is introduced. |
| Empty ACK recognition | Confirmed in source | Only `len == 0` in `Acquire` enters `Tail`. Invalid length, CRC, address, or width does not. |
| Hop order and membership unchanged | Confirmed by source review | P51 uses `F35_initialize_identity()` and the existing `F35_set_hops()`. The P51 bind channel is the existing channel 28. No P51 hop table is added. |
| Operational payloads unchanged | Defect / exception | P51 calls `F35_build_control_packet()` but then forces `packet[1]` to `1` when zero. This is a P51-specific payload alteration and is not “preserve all existing operational behavior” for zero-throttle frames. It needs explicit acceptance or removal. |
| F35 production behavior unchanged | Confirmed statically | P51 dispatch is gated by `sub_protocol == SGF22_P51`; existing F35 callback, constants, identity and payload code remain in the F35 path. |
| No premature flight transition | Confirmed in source | Flight starts only after confirmation `remaining` reaches zero, or the explicit no-bind startup path. A valid ACK does not directly enter flight. |
| No diagnostic-dependent transition | Confirmed for staged candidate, uncertain for STOCK_HANDSHAKE | P51 source has no diagnostic event calls and the build configuration is `debug_option=none`. STOCK_HANDSHAKE's manifest says `debug_option=native` and its binary emits diagnostic events. Its source-level timing impact cannot be reconstructed from the supplied artifact. |
| Normal stock bind cadence | Confirmed for candidate | Tail A0 and A1 starts are on the 15,917 µs candidate grid. The stock observed grid is approximately 15,910–15,919 µs, so this is close but not identical. |

## Confirmed defects

1. The implementation changes zero-valued P51 operational throttle bytes to `0x01`. That violates a literal preservation-of-operational-payloads requirement. It is isolated to P51 and does not alter F35, but it is still an intentional payload mutation.
2. The implementation hard-codes 14 A1 opportunities. The preserved addendum records that stock A1 counts and the total stock confirmation length are not proven. This is a compatibility assumption, not a demonstrated stock reproduction.

## Uncertain receiver requirements

The available evidence does not establish that the receiver requires two extra A0 packets, a grid-aligned A1 handoff, all 14 A1 packets, or any particular 50/51 reply. It establishes that these behaviors were observed in stock recordings and that V13's first A1 is approximately 0.93–1.40 ms after the ACK listen phase. A stock binary with diagnostic logging cannot resolve the exact source-level handoff without a decoded event trace tied to the callback ticks.

## Conclusion

For the requested handoff question, the candidate does implement dynamic identity, valid empty-ACK recognition, two extra A0 packets, and a full-slot transition into A1. The first A1 is not approximately 1 ms after the final extra A0. The principal confirmed implementation defect is the forced zero-throttle payload substitution. The principal evidence gap is the absence of STOCK_HANDSHAKE source and a trustworthy callback/event trace, which prevents claiming exact stock equivalence.
