# Optional P51 control source inventory

`p51-v13/buildsrc/Multiprotocol/P51_control.h` is executable bench-only firmware code guarded by both `P51_DIAG_USB` and `P51_CONTROL_USB`, not merely a design contract. It is included from `Multiprotocol.ino` and called by the optional main-loop USB service. It parses XOR-framed HOPDIAG-style commands, returns sequence-numbered `Z` acknowledgments, enforces a one-run authorization and a 2-second host heartbeat watchdog, and exposes `PING`, `STATUS`, `ENTER`, `SET RX/OPT`, `AUTHORIZE`, bounded `RUN`, `STOP`, `RESET`, and `RELEASE`.

The header changes RF state through `p51_ctrl_rf_off()` (clears `remote_callback`, invokes `XN297_SetTxRxMode(TXRX_OFF)`, ends bind) and through `RUN` (sets RX/Option, bind flags and a start request). It does not implement the 11-field initialization roadmap or atomic `BEGIN/PARAM/COMMIT`; these are simulator-only proposals. It does not itself define RF packet payloads, hop arithmetic, or an alternative scheduler. Its service function reads at most 64 USB input bytes or writes one bounded output chunk per invocation. It can affect scheduler occupancy through USB command service; physical timing bounds are unverified.

The existing R2 binary is unchanged. Historical USB integration remains pending Claude's independent regression audit; no further firmware build is implied by this simulator milestone.
