/* HOPDIAG-NG IRX4 receive-only capture firmware: STM32F103 board layer for the iRangeX IRX4 Plus (and other
 * MULTI-Module STM32 4-in-1 boards with the same pin map and a native USB port).
 *
 * This is NOT the MULTI-Module firmware. It contains no radio-control protocol and no transmit code. All RF work is
 * in hdrx.c (receive-only, guarded), controlled from the host over the native USB port.
 *
 * Module-bay compatibility (0.3.0): so that EdgeTX "Flash external Multi" can install and replace this firmware, the
 * board layer implements, with MULTI-Module's own code (Multiprotocol.ino pollBoot / Mprotocol_serial_init,
 * Telemetry.ino multi_send_status, Pins.h), the three capabilities the MULTI firmware signature declares:
 *   - bootloader layout: linked above the MULTI STM32 bootloader (board MULTI_STM32_WITH_BOOT, 0x08002000);
 *   - CHECK_FOR_BOOTLOADER: after power-up, until radio traffic is seen, the radio's STK500 sync (0x30 0x20 at
 *     57600 baud on the module-bay serial input) resets the module into its bootloader. A radio-menu update needs
 *     the radio's power cut to reach the module: unplug USB first (as with MultiProtocol);
 *   - MULTI_TELEMETRY: MULTI status frames to the radio (wire, not RF) every 500 ms while the radio sends frames,
 *     stating this firmware's version and that no radio protocol is available (the "valid protocol" flag is never
 *     set). The radio's channel frames are read only to detect input and the telemetry polarity request; nothing
 *     in them reaches the radio chips.
 * None of this touches the radio chips. The USARTs are register-driven (see mm_usart_begin): the pinned core has no
 * USART2/USART3 interrupt handlers (C1-01).
 *
 * Build: multi4in1:STM32F1:multistm32f103cb:debug_option=native (native USB serial), see build/build_irx4_rx.sh.
 * Pin map taken from Multiprotocol/Pins.h of DIY-Multiprotocol-TX-Module (GPL-3.0). GPL-3.0-or-later.
 *
 * NOT HARDWARE-VALIDATED: compiled and simulated only.
 */
#include <SPI.h>
#include <libmaple/usart.h>
#include "hdrx.h"

#define PE1_pin       PB4
#define PE2_pin       PB5
#define CC25_CSN_pin  PB6
#define NRF_CSN_pin   PB7
#define CYRF_RST_pin  PB8
#define A7105_CSN_pin PB9
#define CYRF_CSN_pin  PB12
#define SPI_CSN_pin   PA15
#define LED_pin       PA1
#define TX_INV_pin    PB3     /* module-bay serial inverters, as Pins.h (STM32 board) */
#define RX_INV_pin    PB1

/* Firmware signature flags (Binary_Signature.ino): each is present only because the capability is implemented
 * below. The build appends "multi-x<flags>-<version>" from these markers (tools/build_irx4_candidate.py --edgetx). */
#define CHECK_FOR_BOOTLOADER
#define INVERT_TELEMETRY
#define MULTI_TELEMETRY
#define DEBUG_SERIAL            /* host link on the native USB port */
#if defined(CHECK_FOR_BOOTLOADER)
	bool firmwareFlag_CHECK_FOR_BOOTLOADER = true;
#endif
#if defined(INVERT_TELEMETRY)
	bool firmwareFlag_INVERT_TELEMETRY = true;
#endif
#if defined(MULTI_TELEMETRY)
	bool firmwareFlag_MULTI_TELEMETRY = true;
#endif
#if defined(DEBUG_SERIAL)
	bool firmwareFlag_DEBUG_SERIAL = true;
#endif
#if defined(MCU_STM32F103CB)
	bool firmwareFlag_MCU_STM32F103CB = true;
#endif

SPIClass SPI_2(2);

static const uint8_t CSN[HDRX_NCHIP] = { NRF_CSN_pin, CC25_CSN_pin, A7105_CSN_pin, CYRF_CSN_pin };

extern "C" {

void hal_cs(uint8_t chip, uint8_t level) { digitalWrite(CSN[chip], level ? HIGH : LOW); }

uint8_t hal_spi(uint8_t out)
{
	SPI2_BASE->DR = out;
	while (!(SPI2_BASE->SR & SPI_SR_RXNE)) ;
	return (uint8_t)SPI2_BASE->DR;
}

/* A7105 three-wire read, as SPI_SDI_Read() in the MULTI-Module firmware */
uint8_t hal_spi_read3w(void)
{
	uint8_t rx;
	noInterrupts();
	while (!(SPI2_BASE->SR & SPI_SR_TXE)) ;
	while (SPI2_BASE->SR & SPI_SR_BSY) ;
	SPI2_BASE->CR1 &= ~SPI_CR1_SPE;
	SPI2_BASE->CR1 |= SPI_CR1_BIDIMODE;
	SPI2_BASE->CR1 &= ~SPI_CR1_BIDIOE;
	volatile uint8_t x = SPI2_BASE->DR; (void)x;
	SPI2_BASE->CR1 |= SPI_CR1_SPE;
	SPI2_BASE->CR1 &= ~SPI_CR1_SPE;
	while (!(SPI2_BASE->SR & SPI_SR_RXNE)) ;
	rx = (uint8_t)SPI2_BASE->DR;
	SPI2_BASE->CR1 &= ~SPI_CR1_BIDIMODE;
	SPI2_BASE->CR1 |= SPI_CR1_SPE;
	interrupts();
	return rx;
}

uint32_t hal_micros(void) { return micros(); }
void hal_delay_us(uint32_t us) { while (us > 10000) { delayMicroseconds(10000); us -= 10000; } delayMicroseconds(us); }

/* antenna switch, as rf_switch() in the MULTI-Module firmware */
void hal_antenna(uint8_t chip)
{
	digitalWrite(PE1_pin, LOW); digitalWrite(PE2_pin, LOW);
	if (chip == HDRX_CC2500) digitalWrite(PE2_pin, HIGH);
	else if (chip == HDRX_CYRF) { digitalWrite(PE2_pin, HIGH); digitalWrite(PE1_pin, HIGH); }
	else if (chip == HDRX_NRF) digitalWrite(PE1_pin, HIGH);
}

void hal_cyrf_reset(uint8_t level) { digitalWrite(CYRF_RST_pin, level ? HIGH : LOW); }

int hal_getc(void) { return Serial.available() ? Serial.read() : -1; }

/* Output: the non-blocking USB ring of HOPDIAG 3.2-3.4.1 (SGF22_nrf24l01.ino, F35_HOPDIAG_USB), the path used on the
 * IRX4 for every HOPDIAG hardware session: lines go into a 2 KB ring and loop() hands at most one 64-byte USB packet
 * per pass to usb_cdcacm_tx, which takes what the endpoint accepts. Serial.write can wait on the USB endpoint; this
 * never waits. Adaptation: whole lines only (a line that does not fit is dropped, not cut), drops counted in bytes and
 * reported by "info" (usbdrop=). */
extern uint32 usb_cdcacm_tx(const uint8 *buf, uint32 len);
static char out_ring[2048];
static uint16_t out_h, out_t;
static uint32_t out_drops;
uint16_t out_free(void) { return (uint16_t)((out_t - out_h - 1) & (sizeof out_ring - 1)); }
void hal_write(const char *s, unsigned n)
{
	if (!Serial || n > out_free()) { out_drops += n; return; }
	while (n--) { out_ring[out_h] = *s++; out_h = (uint16_t)((out_h + 1) & (sizeof out_ring - 1)); }
}
uint32_t hal_out_drops(void) { return out_drops; }
void out_flush(void)
{
	uint8_t tmp[64]; uint8_t n = 0; uint16_t t = out_t;
	while (t != out_h && n < sizeof tmp) { tmp[n++] = (uint8_t)out_ring[t]; t = (uint16_t)((t + 1) & (sizeof out_ring - 1)); }
	if (!n) return;
	out_t = (uint16_t)((out_t + (Serial ? usb_cdcacm_tx(tmp, n) : n)) & (sizeof out_ring - 1));   /* no host: discard */
}

} /* extern "C" */

/* ================================================================== module bay (radio side), receive-only */
#define MM_VER_MAJOR 0          /* = HDRX_VERSION 0.3.1 */
#define MM_VER_MINOR 3
#define MM_VER_REV   1
#define MM_VER_PATCH 0
#define BOOT_WAIT_30_IDLE 0
#define BOOT_WAIT_30_DATA 1
#define BOOT_WAIT_20      2
#define BOOT_READY        3
static uint8_t BootTimer, BootState, NotBootChecking, BootCount;
static uint8_t mm_rx[36], mm_idx;
static uint32_t mm_last_byte_us, mm_last_frame_ms, mm_last_status_ms;
static uint8_t mm_protocol, mm_inv = 1;

/* The pinned core (multi4in1:STM32F1 1.3.1, usart_f1.c) leaves __irq_usart2 and __irq_usart3 commented out: they
 * are weak aliases of the default handler, which never returns. HardwareSerial::begin() enables RXNEIE, so Serial2 /
 * Serial3 would hang the MCU on the first module-bay byte (Grok C1-01, 63b3a36). The USARTs are therefore driven as
 * MultiProtocol drives them (Multiprotocol.ino usart2_begin / usart3_begin, pollBoot, __irq_usart2):
 *   - USART2 (PA3, from the radio): transmit disabled. Boot check: RXNEIE off, the status register is polled.
 *     Normal mode: RXNEIE on, received bytes without error flags go into a ring from this file's own __irq_usart2;
 *   - USART3 (PB10, to the radio): transmit only, no interrupt; the status frame is sent one byte per TXE poll.
 * Both handlers are defined here, so no USART interrupt can reach the default handler. */
#define MM_RING 64
static volatile uint8_t mm_ring[MM_RING];
static volatile uint8_t mm_rh, mm_rt;
static volatile uint32_t mm_isr_last_us, mm_rx_errors;
static uint8_t mm_tx[28], mm_tx_n, mm_tx_i;

static void mm_usart_begin(usart_dev *dev, uint8_t rx_pin, uint8_t tx_pin, uint32_t baud, uint32_t config)
{
	usart_init(dev);
	usart_config_gpios_async(dev, PIN_MAP[rx_pin].gpio_device, PIN_MAP[rx_pin].gpio_bit,
	                         PIN_MAP[tx_pin].gpio_device, PIN_MAP[tx_pin].gpio_bit, config);
	usart_set_baud_rate(dev, STM32_PCLK1, baud);
	usart_enable(dev);                              /* sets TE, RE, RXNEIE, UE: adjusted by the callers */
}

/* Mprotocol_serial_init (STM32): boot=1 -> 57600 8N1, polled (pollBoot); boot=0 -> 100000 8E2, interrupt-received */
static void mm_serial_init(uint8_t boot)
{
	nvic_irq_disable(NVIC_USART2);
	mm_usart_begin(USART2, PA3, PA2, boot ? 57600 : 100000, boot ? SERIAL_8N1 : SERIAL_8E2);
	USART2_BASE->CR1 &= ~(USART_CR1_TE | USART_CR1_RXNEIE);
	nvic_irq_disable(NVIC_USART2);                  /* usart_init() enabled it */
	(void)USART2_BASE->SR; (void)USART2_BASE->DR;
	mm_rh = mm_rt = 0;
	if (!boot) {
		USART2_BASE->CR1 |= USART_CR1_RXNEIE;
		nvic_irq_enable(NVIC_USART2);
	}
}

static void mm_telemetry_init(void)
{
	nvic_irq_disable(NVIC_USART3);
	mm_usart_begin(USART3, PB11, PB10, 100000, SERIAL_8E2);
	USART3_BASE->CR1 &= ~(USART_CR1_RE | USART_CR1_RXNEIE | USART_CR1_TXEIE | USART_CR1_TCIE);
	nvic_irq_disable(NVIC_USART3);                  /* usart_init() enabled it; USART3 is polled */
}

extern "C" {                                    /* interrupt vectors (C linkage, override the core's weak aliases) */
void __irq_usart2(void)
{
	uint32_t sr = USART2_BASE->SR;
	if (sr & USART_SR_RXNE) {
		uint8_t b = (uint8_t)USART2_BASE->DR;            /* reading DR also clears the error flags read above */
		if ((sr & 0x0F) == 0) {                           /* no parity / framing / noise / overrun error */
			uint8_t h = (uint8_t)((mm_rh + 1) % MM_RING);
			if (h != mm_rt) { mm_ring[mm_rh] = b; mm_rh = h; }
		} else mm_rx_errors++;
		mm_isr_last_us = micros();
	} else if (sr & 0x0F) {
		(void)USART2_BASE->DR;
	}
}
void __irq_usart3(void)
{
	USART3_BASE->CR1 &= ~(USART_CR1_RXNEIE | USART_CR1_TXEIE | USART_CR1_TCIE);   /* never enabled; defensive */
}
}

static int mm_getc(void)
{
	if (mm_rt == mm_rh) return -1;
	uint8_t b = mm_ring[mm_rt];
	mm_rt = (uint8_t)((mm_rt + 1) % MM_RING);
	return b;
}

/* pollBoot() of Multiprotocol.ino, unchanged in logic (STM32 branch: status-register polling): the radio's 0x30 0x20
 * with no other traffic resets into the bootloader; more than 4 bytes in a burst is normal radio traffic and ends the
 * check for this power-up, as in MultiProtocol. While the module has seen radio traffic, it does not re-enter the
 * check: a radio-menu firmware update needs the module to be power-cycled by the radio, so USB must be unplugged
 * first (USB would keep it powered). */
static void mm_poll_boot(void)
{
	uint8_t lState = BootState;
	uint8_t millisTime = (uint8_t)millis();
	if (USART2_BASE->SR & USART_SR_RXNE) {
		uint8_t rxchar = (uint8_t)USART2_BASE->DR;
		BootCount += 1;
		if (lState == BOOT_WAIT_30_IDLE || lState == BOOT_WAIT_30_DATA) {
			if (lState == BOOT_WAIT_30_IDLE) BootTimer = millisTime;
			lState = rxchar == 0x30 ? BOOT_WAIT_20 : BOOT_WAIT_30_DATA;
		} else if (lState == BOOT_WAIT_20 && rxchar == 0x20) lState = BOOT_READY;
	} else {
		if (USART2_BASE->SR & 0x0F) (void)USART2_BASE->DR;      /* clear an error flag left without RXNE */
		if (lState != BOOT_WAIT_30_IDLE) {
			uint8_t time = millisTime - BootTimer;
			if (time > 5) {
				if (BootCount > 4) {                    /* run normally */
					NotBootChecking = 0xFF;
					mm_serial_init(0);
				} else if (lState == BOOT_READY) {
					hdrx_init();                        /* radio chips to idle before the reset (receive-only anyway) */
					nvic_sys_reset();
					while (1) ;
				} else {
					lState = BOOT_WAIT_30_IDLE;
					BootCount = 0;
				}
			}
		}
	}
	BootState = lState;
}

/* the radio's frames (header 0x54..0x57, 26..36 bytes, then a pause): input present, protocol number and the
 * telemetry polarity request (byte 26 bit 3, INVERT_TELEMETRY_TX in MULTI). Nothing else is used. */
static void mm_frame(uint8_t n)
{
	mm_last_frame_ms = millis();
	mm_protocol = (uint8_t)((mm_rx[1] & 0x1F) + ((mm_rx[0] & 1) ? 0 : 32));
	if (n > 26) {
		mm_protocol |= mm_rx[26] & 0xC0;
		uint8_t inv = (mm_rx[26] & 0x08) ? 1 : 0;
		if (inv != mm_inv) {
			mm_inv = inv;
			digitalWrite(TX_INV_pin, inv ? HIGH : LOW);
			digitalWrite(RX_INV_pin, inv ? HIGH : LOW);
		}
	}
}

static void mm_poll_frames(void)
{
	int c;
	while ((c = mm_getc()) >= 0) {
		if (!mm_idx && (c & 0xFC) != 0x54) continue;
		if (mm_idx < sizeof mm_rx) mm_rx[mm_idx++] = (uint8_t)c;
	}
	noInterrupts(); uint32_t last = mm_isr_last_us; interrupts();
	if (mm_idx && micros() - last > 500) {          /* the ring is empty and the line has paused: frame ended */
		if (mm_idx >= 26) mm_frame(mm_idx);
		mm_idx = 0;
	}
}

/* multi_send_status() of Telemetry.ino for a firmware with no protocol list: flags = input signal + serial mode,
 * never "valid protocol"; version; no channel order (0); next/prev/name/sub-protocol empty. */
static void mm_status(void)
{
	uint8_t f[28] = { 'M', 'P', 0x01, 24 };
	uint8_t flags = 0x02;                               /* serial mode */
	if (millis() - mm_last_frame_ms < 1000) flags |= 0x01;   /* input signal */
	f[4] = flags; f[5] = MM_VER_MAJOR; f[6] = MM_VER_MINOR; f[7] = MM_VER_REV; f[8] = MM_VER_PATCH;
	if (mm_tx_i < mm_tx_n) return;                      /* previous frame still being sent */
	memcpy(mm_tx, f, sizeof f); mm_tx_n = sizeof f; mm_tx_i = 0;
}

static void mm_telemetry_poll(void)                     /* one byte per transmit-register-empty, never waits */
{
	if (mm_tx_i < mm_tx_n && (USART3_BASE->SR & USART_SR_TXE)) USART3_BASE->DR = mm_tx[mm_tx_i++];
}

static void mm_poll(void)
{
	if (!NotBootChecking) { mm_poll_boot(); return; }
	mm_poll_frames();
	mm_telemetry_poll();
	uint32_t ms = millis();
	if (mm_protocol && ms - mm_last_frame_ms < 1000 && ms - mm_last_status_ms > 500) {   /* MULTI_TIME */
		mm_last_status_ms = ms;
		mm_status();
	}
}

void setup()
{
	afio_cfg_debug_ports(AFIO_DEBUG_NONE);          /* PB3, PB4 and PA15 as ordinary pins */
	for (uint8_t c = 0; c < HDRX_NCHIP; c++) { pinMode(CSN[c], OUTPUT); digitalWrite(CSN[c], HIGH); }
	pinMode(SPI_CSN_pin, OUTPUT); digitalWrite(SPI_CSN_pin, HIGH);
	pinMode(CYRF_RST_pin, OUTPUT); digitalWrite(CYRF_RST_pin, LOW);
	pinMode(PE1_pin, OUTPUT); pinMode(PE2_pin, OUTPUT);
	pinMode(LED_pin, OUTPUT);
	pinMode(TX_INV_pin, OUTPUT); pinMode(RX_INV_pin, OUTPUT);
	digitalWrite(TX_INV_pin, HIGH); digitalWrite(RX_INV_pin, HIGH);   /* INVERT_TELEMETRY: as MULTI at start-up */
	mm_telemetry_init();
	mm_serial_init(1);                                                 /* CHECK_FOR_BOOTLOADER: start in boot check */
	Serial.begin(115200);
	SPI_2.end();
	SPI2_BASE->CR1 &= ~SPI_CR1_DFF_8_BIT;
	SPI_2.begin();
	SPI2_BASE->CR1 &= ~SPI_CR1_LSBFIRST;
	SPI2_BASE->CR1 &= ~(SPI_CR1_CPOL | SPI_CR1_CPHA);
	SPI2_BASE->CR1 &= ~(SPI_CR1_BR);
	SPI2_BASE->CR1 |= SPI_CR1_BR_PCLK_DIV_8;        /* 4.5 MHz */
	hdrx_init();
}

void loop()
{
	mm_poll();
	hdrx_poll();
	out_flush();
	/* distinctive pattern: two short flashes every two seconds = receive-only capture firmware */
	uint32_t m = millis() % 2000;
	digitalWrite(LED_pin, (m < 60 || (m > 200 && m < 260)) ? HIGH : LOW);
}
