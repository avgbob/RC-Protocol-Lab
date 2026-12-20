#!/usr/bin/env python3
"""Host harness for the IRX4 firmware's module-bay layer (C1, EdgeTX "Flash external Multi"). The REAL section of
firmware/irx4_rx/irx4_rx.ino (from the module-bay marker to setup()) is compiled with g++ against a model of the
STM32 USART registers, the NVIC and libmaple's usart_* calls, in which a received byte with RXNEIE and the NVIC line
enabled calls the USART vector, and a vector the source does not define is the core's never-returning default handler
(as in multi4in1:STM32F1 1.3.1, where __irq_usart2 / __irq_usart3 are commented out: Grok C1-01, 63b3a36).

Checks:
  - no HardwareSerial (Serial2 / Serial3) on the module bay;
  - every USART whose receive interrupt can be enabled has a handler in the source;
  - the radio's STK500 sync 0x30 0x20 at 57600 8N1 after power-up idles the radio chips, then resets;
  - normal radio traffic (100000 8E2) ends the boot check without a reset, frames are received through the interrupt
    ring, and the 28-byte MULTI status frame is sent byte by byte (valid-protocol flag never set);
  - after radio traffic, a later 0x30 0x20 does NOT reset (C1-02: radio-menu updates need USB unplugged);
  - USART3 never has a receive or transmit interrupt enabled."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
INO = os.path.join(H, "..", "firmware", "irx4_rx", "irx4_rx.ino")
fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


src = open(INO, encoding="utf-8").read()
a = src.index("/* ================================================================== module bay")
b = src.index("void setup()")
section = src[a:b]
check("Serial2" not in re.sub(r"/\*.*?\*/", "", section, flags=re.S) and
      "Serial3" not in re.sub(r"/\*.*?\*/", "", section, flags=re.S), "no HardwareSerial on the module bay")
for dev in ("2", "3"):
    check(re.search(r"void __irq_usart%s\s*\(void\)\s*\{" % dev, section) is not None,
          "USART%s has its own interrupt handler in the source (the core's is the default handler)" % dev)

if not shutil.which("g++"):
    print("SKIPPED: g++ not found (static checks above still apply)")
    print("FAILURES: %d" % fails)
    sys.exit(1 if fails else 0)

STUB = r'''
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <deque>
#include <vector>
#include <string>
typedef uint32_t uint32; typedef uint8_t uint8;
static std::vector<uint8_t> tx3;
struct usart_reg_map;
struct DRreg {                                   /* reading DR clears RXNE and the error flags; writing it transmits */
    usart_reg_map *m; uint32_t v = 0;
    operator uint32_t();
    DRreg &operator=(uint32_t x);
};
struct usart_reg_map { volatile uint32_t SR = 0; DRreg DR; volatile uint32_t BRR, CR1 = 0, CR2, CR3, GTPR; int id; };
struct usart_dev { usart_reg_map *regs; int irq; };
static usart_reg_map R2, R3;
DRreg::operator uint32_t() { m->SR &= ~((1u << 5) | 0x0F); return v; }
DRreg &DRreg::operator=(uint32_t x) { v = x; if (m->id == 3) { tx3.push_back((uint8_t)x); } return *this; }
static usart_dev D2 = {&R2, 2}, D3 = {&R3, 3};
#define USART2 (&D2)
#define USART3 (&D3)
#define USART2_BASE (&R2)
#define USART3_BASE (&R3)
#define USART_SR_RXNE (1u << 5)
#define USART_SR_TXE (1u << 7)
#define USART_CR1_TE (1u << 3)
#define USART_CR1_RE (1u << 2)
#define USART_CR1_RXNEIE (1u << 5)
#define USART_CR1_TCIE (1u << 6)
#define USART_CR1_TXEIE (1u << 7)
#define USART_CR1_UE (1u << 13)
#define SERIAL_8N1 0
#define SERIAL_8E2 0x2A
#define STM32_PCLK1 36000000
enum { NVIC_USART2 = 2, NVIC_USART3 = 3 };
enum { PA2 = 2, PA3 = 3, PB10 = 26, PB11 = 27 };
struct pin_info { int gpio_device; int gpio_bit; };
static pin_info PIN_MAP[64];
static bool nvic_on[4];
static int baud[4], cfg[4];
static uint32_t t_us = 0;
static int resets = 0, idles = 0, idle_before_reset = 0, hang = 0;
#define TX_INV_pin 19
#define RX_INV_pin 17
#define HIGH 1
#define LOW 0
static void digitalWrite(int, int) {}
static uint32_t millis() { return t_us / 1000; }
static uint32_t micros() { return t_us; }
static void noInterrupts() {}
static void interrupts() {}
static void usart_init(usart_dev *d) { d->regs->CR1 = 0; nvic_on[d->irq] = true; }
static void usart_config_gpios_async(usart_dev *d, int, int, int, int, unsigned c) { cfg[d->irq] = (int)c; }
static void usart_set_baud_rate(usart_dev *d, uint32_t, uint32_t b) { baud[d->irq] = (int)b; }
static void usart_enable(usart_dev *d) { d->regs->CR1 |= USART_CR1_TE | USART_CR1_RE | USART_CR1_RXNEIE | USART_CR1_UE; }
static void nvic_irq_disable(int i) { nvic_on[i] = false; }
static void nvic_irq_enable(int i) { nvic_on[i] = true; }
static void nvic_sys_reset() { resets++; if (idles) idle_before_reset = 1; throw 1; }
extern "C" void hdrx_init(void) { idles++; }
#define BOOT_WAIT_30_IDLE 0
'''
DRIVER = r'''
static uint8_t BootTimer, BootState, NotBootChecking, BootCount;
static uint8_t mm_rx[36], mm_idx;
static uint32_t mm_last_byte_us, mm_last_frame_ms, mm_last_status_ms;
static uint8_t mm_protocol, mm_inv = 1;
'''
TAIL = r'''
/* the "hardware": one byte on USART2 at the current baud; an interrupt is taken only if RXNEIE and the NVIC line are
   enabled, and goes to the source's own vector (the harness defines no other). */
static void loop_for(uint32_t us)
{
    uint32_t end = t_us + us;
    while (t_us < end) {
        R3.SR |= USART_SR_TXE;                      /* the transmit register empties between polls (>= 120 us) */
        try { mm_poll(); } catch (int) { return; }
        t_us += 50;
    }
}
static void wire(uint8_t b, int at_baud)
{
    if (resets) return;
    if (baud[2] != at_baud) R2.SR |= 0x02;          /* framing error at the wrong baud */
    R2.DR.v = b; R2.SR |= USART_SR_RXNE;
    if ((R2.CR1 & USART_CR1_RXNEIE) && nvic_on[2]) __irq_usart2();
    loop_for(10 * 1000000 / at_baud + 20);          /* the firmware loop runs while the next byte is on the wire */
}
static void frame()
{
    uint8_t f[27] = {0x55, 0x07, 0x00, 0x00};       /* protocol 7, 27 bytes (byte 26: polarity bit 3 set) */
    f[26] = 0x08;
    for (int i = 0; i < 27; i++) wire(f[i], 100000);
    loop_for(2000);                                 /* pause after the frame */
}
int main(int argc, char **argv)
{
    std::string mode = argc > 1 ? argv[1] : "";
    R2.DR.m = &R2; R3.DR.m = &R3; R2.id = 2; R3.id = 3;
    mm_telemetry_init();
    mm_serial_init(1);
    if (mode == "boot") {
        wire(0x30, 57600); wire(0x20, 57600);
        loop_for(20000);
        printf("resets=%d idle_before_reset=%d baud2=%d\n", resets, idle_before_reset, baud[2]);
        return 0;
    }
    /* radio traffic: 100000 8E2 seen while still at 57600 -> more than 4 bytes -> normal mode */
    for (int i = 0; i < 27; i++) wire(0x55, 100000);
    loop_for(20000);
    int normal_baud = baud[2], normal_cfg = cfg[2];
    for (int k = 0; k < 4; k++) { frame(); loop_for(200000); }
    loop_for(600000);
    /* later: the radio's flashing sync without a power cut (USB keeps the module powered) */
    loop_for(3000000);
    for (int k = 0; k < 20; k++) { wire(0x30, 57600); wire(0x20, 57600); loop_for(50000); }
    printf("resets=%d baud2=%d cfg2=%d protocol=%d tx3=%d irq3=%d cr1_3=%u nvic3=%d\n", resets, normal_baud, normal_cfg,
           mm_protocol, (int)tx3.size(), 0, (unsigned)R3.CR1, (int)nvic_on[3]);
    for (size_t i = 0; i < tx3.size() && i < 28; i++) printf("%02x", tx3[i]);
    printf("\n");
    return 0;
}
'''
tmp = tempfile.mkdtemp()
code = STUB + DRIVER.replace("static uint8_t BootTimer, BootState, NotBootChecking, BootCount;", "") + section + TAIL
# the section declares its own state; keep the harness's declarations out if the section has them
if "static uint8_t BootTimer" in section:
    code = STUB + section + TAIL
code = code.replace("#define BOOT_WAIT_30_IDLE 0\n", "", 1) if "#define BOOT_WAIT_30_IDLE" in section else code
open(os.path.join(tmp, "h.cpp"), "w").write(code)
c = subprocess.run(["g++", "-std=c++11", "-O0", "-w", "-o", os.path.join(tmp, "h"), os.path.join(tmp, "h.cpp")],
                   capture_output=True, text=True)
check(c.returncode == 0, "the real module-bay section compiles against the register model%s" % (
    "" if c.returncode == 0 else ": " + c.stderr[:600]))
if c.returncode == 0:
    o = subprocess.run([os.path.join(tmp, "h"), "boot"], capture_output=True, text=True, timeout=30).stdout
    kv = dict(x.split("=") for x in o.split())
    check(kv.get("resets") == "1" and kv.get("idle_before_reset") == "1" and kv.get("baud2") == "57600",
          "0x30 0x20 at 57600 after power-up: radio chips idled, then reset into the bootloader (%s)" % o.strip())
    o = subprocess.run([os.path.join(tmp, "h"), "radio"], capture_output=True, text=True, timeout=60).stdout.split("\n")
    kv = dict(x.split("=") for x in o[0].split())
    st = bytes.fromhex(o[1]) if o[1] else b""
    check(kv.get("baud2") == "100000" and kv.get("cfg2") == str(0x2A), "radio traffic -> 100000 8E2 (%s)" % o[0])
    check(kv.get("protocol") == "7", "frames received through the module's own USART2 interrupt ring (protocol %s)" % kv.get("protocol"))
    check(len(st) == 28 and st[:4] == b"MP\x01\x18" and st[4] & 0x04 == 0 and st[4] & 0x03 == 0x03 and st[5:9] == bytes([0, 3, 1, 0]),
          "MULTI status frame: 28 bytes MP 01 18, input+serial flags, valid-protocol flag clear, version 0.3.1.0 (%s)" % st.hex())
    check(kv.get("resets") == "0", "after radio traffic, a later 0x30 0x20 does not reset (C1-02: unplug USB for radio updates)")
    cr13 = int(kv.get("cr1_3", "0"))
    check(not cr13 & ((1 << 5) | (1 << 7) | (1 << 6)) and kv.get("nvic3") == "0",
          "USART3: no receive / transmit interrupt enabled, NVIC line off (CR1=0x%x)" % cr13)
shutil.rmtree(tmp, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
