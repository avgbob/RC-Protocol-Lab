/* HOPDIAG-NG IRX4 receive-only capture firmware: STM32F103 board layer for the iRangeX IRX4 Plus (and other
 * MULTI-Module STM32 4-in-1 boards with the same pin map and a native USB port).
 *
 * This is NOT the MULTI-Module firmware. It contains no radio-control protocol and no transmit code. It does not
 * answer the radio, so the radio shows no module. All work is in hdrx.c (receive-only, guarded).
 *
 * Build: multi4in1:STM32F1:multistm32f103cb:debug_option=native (native USB serial), see build/build_irx4_rx.sh.
 * Pin map taken from Multiprotocol/Pins.h of DIY-Multiprotocol-TX-Module (GPL-3.0). GPL-3.0-or-later.
 *
 * NOT HARDWARE-VALIDATED: compiled and simulated only.
 */
#include <SPI.h>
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

/* Lines are dropped, never queued without bound, when no host is listening. */
void hal_write(const char *s, unsigned n)
{
	if (!Serial) return;
	Serial.write((const uint8_t *)s, n);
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
	hdrx_poll();
	/* distinctive pattern: two short flashes every two seconds = receive-only capture firmware */
	uint32_t m = millis() % 2000;
	digitalWrite(LED_pin, (m < 60 || (m > 200 && m < 260)) ? HIGH : LOW);
}
