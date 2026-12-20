/* HOPDIAG-NG IRX4 receive-only capture firmware: portable core.
 *
 * RECEIVE ONLY. This image contains no transmit path:
 *   - no MultiProtocol protocol is linked;
 *   - the command set has no transmit verb;
 *   - every radio register write goes through hdrx_wr(), which refuses any value that could put a chip into a
 *     transmit state (see hdrx_guard()). tests/ compiles this same file against chip models that fail on any
 *     transmit state or transmit strobe.
 *
 * The line protocol follows the mpm-v2 radio bench grammar (Raphael Coeffic) for the receive commands, so the
 * HOPDIAG-NG host analysis reads both instruments with one parser. It is an independent implementation.
 *
 * GPL-3.0-or-later. Register sequences for the CC2500, A7105 and CYRF6936 follow DIY-Multiprotocol-TX-Module
 * (Pascal Langer and contributors, GPL-3.0).
 */
#ifndef HDRX_H
#define HDRX_H
#include <stdint.h>

#define HDRX_VERSION "0.3.1-candidate"

enum { HDRX_NRF = 0, HDRX_CC2500 = 1, HDRX_A7105 = 2, HDRX_CYRF = 3, HDRX_NCHIP = 4 };

#ifdef __cplusplus
extern "C" {
#endif

void hdrx_init(void);          /* all four chips to a non-transmitting idle state, banner */
void hdrx_poll(void);          /* call continuously */
uint32_t hdrx_guard_trips(void);

/* ---- hardware abstraction (target: irx4_rx.ino, host: sim/hdrx_sim.c) ---- */
void hal_cs(uint8_t chip, uint8_t level);
uint8_t hal_spi(uint8_t out);            /* 4-wire transfer */
uint8_t hal_spi_read3w(void);            /* A7105: read one byte on the bidirectional data line */
uint32_t hal_micros(void);
void hal_delay_us(uint32_t us);
void hal_antenna(uint8_t chip);          /* antenna switch to this chip */
void hal_cyrf_reset(uint8_t level);
int hal_getc(void);                      /* next host byte or -1 */
void hal_write(const char *s, unsigned n);  /* queue one whole line; never blocks (dropped and counted if no room) */
uint32_t hal_out_drops(void);            /* bytes of output lines dropped because the host was not reading */

#ifdef __cplusplus
}
#endif
#endif
