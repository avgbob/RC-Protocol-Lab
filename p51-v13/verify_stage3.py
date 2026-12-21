"""Static invariants for logger isolation and capture integrity.

These checks exercise source structure; hardware timing still requires the
separate A/B procedure and is not inferred from this test.
"""
from pathlib import Path
import re

s = (Path(__file__).parent / "buildsrc/Multiprotocol/SGF22_nrf24l01.ino").read_text()
main = (Path(__file__).parent / "buildsrc/Multiprotocol/Multiprotocol.ino").read_text()
callback = s.split("static uint16_t __attribute__((unused)) F35_callback()", 1)[1].split("uint16_t SGF22_callback()", 1)[0]
service = s.split("void p51_service()", 1)[1].split("#else", 1)[0]
# Codex (P51_CONTROL_USB) moved the logger into p51_service_body(); p51_service() is now a wrapper whose
# '#if P51_CONTROL_USB ... #else' ends the slice early. Check wrapper + body together (TAKEOVER-D3).
if "static bool p51_service_body()\n{" in s:
    wrapper = s.split("void p51_service()", 1)[1].split("static bool p51_service_body()\n{", 1)[0]
    body = s.split("static bool p51_service_body()\n{", 1)[1].split("\n#else", 1)[0]
    service = wrapper + body
writer = s.split("static void p51_record(", 1)[1].split("#define p51_log", 1)[0]
assert "usb_cdcacm_tx" not in callback
assert "snprintf" not in callback
assert "p51_service" not in callback
assert "p51_flush" not in callback
assert "p51_recording() { return option != 1; }" in s
assert "service_count<2" in main and "diff <= 3000" in main
assert "usb_cdcacm_tx" in service
assert "const uint8_t accepted = sent > chunk ? chunk : sent;" in service and "p51_line_pos += accepted;" in service
assert "P51_LOG_OVERFLOW" in service and "++p51_log_dropped" in s
assert "p51_log_max_us" in service
assert "r.raw_len = raw_len > 6 ? 6 : raw_len" in s
assert "n <= 6 ? packet_in : 0" in callback
assert "P51_A1_ECHO_OK : P51_A1_ECHO_BAD" in callback
assert '"A1_TX_DONE"' in s and '"A1_TX_TIMEOUT"' in s
assert '"A1_RX_TIMEOUT"' in s and '"A1_REPLY"' in s
# The option switch occurs only in the event writer and service; RF state,
# delay returns, and radio calls cannot branch on logging mode.
assert not re.search(r"\boption\b|p51_recording", callback)
for instrumentation in (writer, service):
    assert not re.search(r"\b(F35_state|F35_elapsed|bind_counter|packet_count|rx_tx_addr|hopping_frequency)\s*(?:=|\+\+|--)", instrumentation)
    assert "XN297_" not in instrumentation
assert "cli(); diff=OCR1A-TCNT1; sei();" in main
print("Logger isolation, six-byte payload, loss report, and option-independent logical RF scheduling: PASS")
