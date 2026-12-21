"""Guard the confirmation state transitions against the prior timeout failure."""
from pathlib import Path

s = (Path(__file__).parent / "buildsrc/Multiprotocol/SGF22_nrf24l01.ino").read_text()
send = s.split("case F35_CONFIRM_A1:", 1)[1].split("case F35_FLIGHT_SEND:", 1)[0]
assert "F35_CONFIRM_WAIT_TX" in send
assert "XN297_IsPacketSent()" in send
assert 'p51_log("A1_TX_DONE"' in send
assert 'p51_log("A1_TX_TIMEOUT"' in send
assert 'p51_log("A1_RX_TIMEOUT"' in send
assert "if(p51_config.listen)" in send
assert "XN297_SetTxRxMode(RX_EN)" in send
assert "p51_read_confirm()" in send
assert "if(!bind_counter) F35_start_flight(); else F35_state = F35_CONFIRM_A1;" in send
assert "F35_elapsed += F35_POLL_US" in send
assert "return SGF22_F35_BIND_PERIOD - F35_elapsed" in send
assert "if(n > 6) return 255" in s
print("Confirmation TX completion, TX timeout, RX timeout and bounded decode paths present")
