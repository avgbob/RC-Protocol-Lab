"""Guard stock-grid tail and operational-only reconnect selection."""
from pathlib import Path
s = (Path(__file__).parent / "buildsrc/Multiprotocol/SGF22_nrf24l01.ino").read_text()
init = s.split("static void __attribute__((unused)) F35_init()", 1)[1].split("static uint16_t __attribute__((unused)) F35_callback()", 1)[0]
acquire = s.split("case F35_ACQUIRE_LISTEN:", 1)[1].split("case F35_CONFIRM_A1:", 1)[0]
assert "if(p51_config.reconnect)" in init
assert "F35_start_flight();" in init
assert "p51_post_ack_a0 = 2" in acquire
assert "if(--p51_post_ack_a0 == 0)" in acquire
assert "bind_counter = p51_config.a1_count" in acquire
assert "p51_log(A0_POST_ACK" in acquire
assert "if(p51_config.stock_grid)" in acquire
assert "return F35_elapsed >= SGF22_F35_BIND_PERIOD ? F35_POLL_US : SGF22_F35_BIND_PERIOD - F35_elapsed" in acquire
assert "return 100;" in acquire  # V13 first-A1 timing for non-grid modes
print("Stock-grid A0 tail and RX07/08 operational-only path: PASS")
