/* USA-D reproduction. Pristine XN297_ReadEnhancedPayload from
 * pascallanger/DIY-Multiprotocol-TX-Module bcf063c
 * Multiprotocol/XN297_EMU.ino lines 422-452, plus the helpers it calls
 * (same file; bit_reverse and crc16_update from Multiprotocol.ino).
 *
 * The stock reader has one inserted line: memset of its 32-byte stack
 * buffer. Upstream leaves that buffer uninitialized. Two poison values
 * show when a result depends on a byte the radio copy did not write.
 * A shadow twin (same control flow, checked indexes) classifies every
 * read for PCF sizes 0..63. AddressSanitizer covers reads/writes past
 * the 32-byte object. No firmware tree is modified.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/wait.h>

#define XN297_SCRAMBLE_SEED 0xE3B14BE0u
#define XN297_NRF 0
#define XN297_CC2500 1

uint16_t crc;
uint16_t crc16_polynomial;
uint32_t xn297_lfsr;
int xn297_scramble_enabled, xn297_crc, xn297_rf;
uint8_t xn297_addr_len;
uint8_t xn297_tx_addr[5], xn297_rx_addr[5];
static uint8_t xn297_pid;

static uint8_t usa_d_poison;
static uint8_t air[64];
static int air_len;
static int read_calls_nrf, read_calls_cc;
static uint8_t usa_d_crc_off_tail;
static int usa_d_crc_off_dropped; /* 1 if upstream send length omitted the last byte */

static int failures;

static void fail(const char *msg)
{
	printf("FAIL %s\n", msg);
	failures++;
}

static uint8_t bit_reverse(uint8_t b_in)
{
	uint8_t b_out = 0;
	for (uint8_t i = 0; i < 8; ++i) {
		b_out = (uint8_t)((b_out << 1) | (b_in & 1));
		b_in >>= 1;
	}
	return b_out;
}

static void crc16_update(uint8_t a, uint8_t bits)
{
	crc ^= (uint16_t)a << 8;
	while (bits--)
		if (crc & 0x8000)
			crc = (uint16_t)((crc << 1) ^ crc16_polynomial);
		else
			crc = (uint16_t)(crc << 1);
}

static uint8_t XN297_scramble_byte(void)
{
	uint8_t s = (uint8_t)(xn297_lfsr >> 24);
	xn297_lfsr = (xn297_lfsr << 8) | (uint32_t)(uint8_t)(s ^ (xn297_lfsr >> 8)) << 4;
	return s;
}

static void XN297_scramble_init(void)
{
	xn297_lfsr = xn297_scramble_enabled ? XN297_SCRAMBLE_SEED : 0;
}

static uint8_t XN297_crc_scramble(uint8_t b)
{
	crc16_update(b, 8);
	return (uint8_t)(b ^ XN297_scramble_byte());
}

static uint8_t XN297_unscramble_crc(uint8_t b)
{
	b = (uint8_t)(b ^ XN297_scramble_byte());
	crc16_update(b, 8);
	return b;
}

/* Radio model. Both transceivers copy exactly the number of bytes the
 * caller asks for. Bytes past the pipe image stay at the poison the
 * reader wrote, which is the uninitialized tail. Asking for more than
 * 32 bytes walks off the reader's uint8_t buffer[32] (ASan). */
static void radio_read(uint8_t *msg, uint8_t length)
{
	for (uint8_t i = 0; i < length; i++)
		msg[i] = (i < air_len) ? air[i] : 0x00;
}

static void NRF24L01_ReadPayload(uint8_t *data, uint8_t length)
{
	read_calls_nrf++;
	radio_read(data, length);
}

static void CC2500_ReadData(uint8_t *dpbuffer, uint8_t len)
{
	read_calls_cc++;
	radio_read(dpbuffer, len);
}

static void XN297_ReceivePayload(uint8_t *msg, uint8_t len)
{
	if (xn297_crc)
		len = (uint8_t)(len + 2);
	if (xn297_rf == XN297_NRF)
		NRF24L01_ReadPayload(msg, len);
	else
		CC2500_ReadData(msg, len);
}

static void XN297_SendPayload(uint8_t *msg, uint8_t len)
{
	/* TX buffer is optional 0x55 (NRF, address < 4) || address || PCF/payload/CRC.
	 * The RX FIFO starts at the PCF. */
	int skip = xn297_addr_len;
	if (xn297_rf == XN297_NRF && xn297_addr_len < 4)
		skip += 1;
	if (skip > len)
		skip = len;
	air_len = len - skip;
	if (air_len > (int)sizeof air)
		air_len = (int)sizeof air;
	memcpy(air, msg + skip, (size_t)air_len);
}

/* Verbatim XN297_WriteEnhancedPayload, pid lifted so tests can reset it. */
static void XN297_WriteEnhancedPayload(uint8_t *msg, uint8_t len, uint8_t noack)
{
	uint8_t buf[64];
	uint8_t last = 0;
	/* Upstream stages this in uint8_t buf[32]. The generator is wider so a
	 * long frame can be built for the reader tests. last>32 is reported. */

	if (xn297_rf == XN297_NRF && xn297_addr_len < 4)
		buf[last++] = 0x55;

	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		buf[last++] = XN297_crc_scramble(xn297_tx_addr[xn297_addr_len - i - 1]);

	buf[last++] = XN297_crc_scramble((uint8_t)((len << 1) | (xn297_pid >> 1)));
	buf[last] = (uint8_t)((xn297_pid << 7) | (noack << 6));

	if (len) {
		buf[last] = XN297_crc_scramble((uint8_t)(buf[last] | (bit_reverse(msg[0]) >> 2)));
		for (uint8_t i = 0; i < len - 1; ++i) {
			last++;
			buf[last] = XN297_crc_scramble((uint8_t)((bit_reverse(msg[i]) << 6) | (bit_reverse(msg[i + 1]) >> 2)));
		}
		last++;
		buf[last] = (uint8_t)(bit_reverse(msg[len - 1]) << 6);
	}
	crc16_update(buf[last], 2);
	buf[last] = (uint8_t)(buf[last] ^ ((xn297_lfsr >> 24) & 0xc0));

	if (xn297_crc) {
		crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
		buf[last++] |= (uint8_t)((crc >> 8) >> 2);
		buf[last++] = (uint8_t)(((crc >> 8) << 6) | ((crc & 0xff) >> 2));
		buf[last++] = (uint8_t)((crc & 0xff) << 6);
	}
	xn297_pid = (uint8_t)((xn297_pid + 1) & 0x03);
	usa_d_crc_off_dropped = 0;
	if (!xn297_crc) {
		/* Upstream passes `last`, the index of the final byte, not the count.
		 * With CRC on, the three last++ above already made it a count. */
		usa_d_crc_off_tail = buf[last];
		usa_d_crc_off_dropped = 1;
	}
	if (last > 32)
		printf("note: writer staging length %u exceeds upstream buf[32] (payload %u addr %u crc %d)\n",
			last, len, xn297_addr_len, xn297_crc);
	XN297_SendPayload(buf, last);
}

/* STOCK. Body of XN297_ReadEnhancedPayload at bcf063c, plus the poison fill. */
static uint8_t XN297_ReadEnhancedPayload(uint8_t *msg, uint8_t len)
{
	uint8_t buffer[32];
	uint8_t pcf_size;
	memset(buffer, usa_d_poison, sizeof buffer); /* NOT in upstream */

	XN297_ReceivePayload(buffer, len + 2);
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	pcf_size = XN297_unscramble_crc(buffer[0]) >> 1;
	if (pcf_size > 32)
		return 255;
	for (uint8_t i = 0; i < pcf_size; i++) {
		msg[i] = bit_reverse((uint8_t)(((buffer[i + 1] << 2) | (buffer[i + 2] >> 6)) ^ (xn297_lfsr >> 22)));
		XN297_unscramble_crc(buffer[i + 1]);
	}
	crc16_update((uint8_t)((buffer[pcf_size + 1] ^ (xn297_lfsr >> 24)) & 0xc0), 2);

	if (!xn297_crc)
		return pcf_size;

	crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
	uint16_t crcxored = (uint16_t)((buffer[pcf_size + 1] << 10) | (buffer[pcf_size + 2] << 2) | (buffer[pcf_size + 3] >> 6));
	if (crc == crcxored)
		return pcf_size;
	return 255;
}

/* Candidate. Same body. Two guards, neither changes a PCF that fits:
 *  - never ask the radio for more bytes than buffer[32] can hold
 *  - if the decoded length exceeds the caller's len, return 255 before
 *    any msg[] store and before any index past the copied prefix.
 * A fitting packet, including a shorter one, falls through unmodified.
 */
static uint8_t XN297_ReadEnhancedPayload_cand(uint8_t *msg, uint8_t len)
{
	uint8_t buffer[32];
	uint8_t pcf_size;
	uint8_t cap = len;
	int refused_width = 0;
	memset(buffer, usa_d_poison, sizeof buffer);

	if (xn297_crc && cap > 28) {
		cap = 28;
		refused_width = 1;
	} else if (!xn297_crc && cap > 30) {
		cap = 30;
		refused_width = 1;
	}
	XN297_ReceivePayload(buffer, cap + 2);
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	pcf_size = XN297_unscramble_crc(buffer[0]) >> 1;
	if (refused_width || pcf_size > 32 || pcf_size > len)
		return 255;
	for (uint8_t i = 0; i < pcf_size; i++) {
		msg[i] = bit_reverse((uint8_t)(((buffer[i + 1] << 2) | (buffer[i + 2] >> 6)) ^ (xn297_lfsr >> 22)));
		XN297_unscramble_crc(buffer[i + 1]);
	}
	crc16_update((uint8_t)((buffer[pcf_size + 1] ^ (xn297_lfsr >> 24)) & 0xc0), 2);

	if (!xn297_crc)
		return pcf_size;

	crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
	uint16_t crcxored = (uint16_t)((buffer[pcf_size + 1] << 10) | (buffer[pcf_size + 2] << 2) | (buffer[pcf_size + 3] >> 6));
	if (crc == crcxored)
		return pcf_size;
	return 255;
}

/* HOPDIAG F35_hd_read (hopdiag 3.4.1 SGF22_nrf24l01.ino). Fixed 1-byte
 * width. Not a general replacement for the shared function. */
static uint8_t F35_hd_read(uint8_t *pid, uint8_t *msg)
{
	uint8_t buffer[32];
	memset(buffer, usa_d_poison, sizeof buffer);
	XN297_ReceivePayload(buffer, 1 + 2);
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	uint8_t pcf = XN297_unscramble_crc(buffer[0]);
	uint8_t pcf_size = pcf >> 1;
	*pid = (uint8_t)(((pcf & 1) << 1) | (((buffer[1] ^ (xn297_lfsr >> 24)) >> 7) & 1));
	if (pcf_size > 1)
		return 255;
	for (uint8_t i = 0; i < pcf_size; i++) {
		msg[i] = bit_reverse((uint8_t)(((buffer[i + 1] << 2) | (buffer[i + 2] >> 6)) ^ (xn297_lfsr >> 22)));
		XN297_unscramble_crc(buffer[i + 1]);
	}
	crc16_update((uint8_t)((buffer[pcf_size + 1] ^ (xn297_lfsr >> 24)) & 0xc0), 2);
	if (!xn297_crc)
		return pcf_size;
	crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
	uint16_t crcxored = (uint16_t)((buffer[pcf_size + 1] << 10) | (buffer[pcf_size + 2] << 2) | (buffer[pcf_size + 3] >> 6));
	return crc == crcxored ? pcf_size : 255;
}

/* ---- shadow oracle: same control flow, every buffer index checked ---- */

static int sh_copied;
static int sh_bad_read;
static int sh_bad_write;
static int sh_max_read;
static uint8_t sh_mem[48];
static uint8_t sh_def[48];

static uint8_t SH(int i)
{
	if (i > sh_max_read)
		sh_max_read = i;
	if (i < 0 || i >= 32 || !sh_def[i])
		sh_bad_read++;
	if (i < 0 || i >= 48)
		return 0;
	return sh_mem[i];
}

static void shadow_receive(uint8_t len_arg)
{
	uint8_t n = (uint8_t)(len_arg + 2);
	if (xn297_crc)
		n = (uint8_t)(n + 2);
	memset(sh_mem, usa_d_poison, sizeof sh_mem);
	memset(sh_def, 0, sizeof sh_def);
	sh_copied = n;
	sh_bad_read = 0;
	sh_bad_write = 0;
	sh_max_read = -1;
	for (uint8_t i = 0; i < n && i < 48; i++) {
		sh_mem[i] = (i < air_len) ? air[i] : 0x00;
		if (i < 32)
			sh_def[i] = 1;
		else
			sh_bad_write++; /* receive wrote past buffer[32] */
	}
}

static uint8_t shadow_stock(uint8_t *msg, uint8_t len)
{
	uint8_t pcf_size;
	shadow_receive(len);
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	pcf_size = SH(0) >> 1;
	/* unscramble of buffer[0] already counted; redo CRC state properly:
	 * SH() does not update crc. Replay buffer[0] through the real helper. */
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	pcf_size = XN297_unscramble_crc(SH(0)) >> 1;
	if (pcf_size > 32)
		return 255;
	for (uint8_t i = 0; i < pcf_size; i++) {
		uint8_t b1 = SH(i + 1);
		uint8_t b2 = SH(i + 2);
		if (i >= len)
			sh_bad_write++;
		msg[i] = bit_reverse((uint8_t)(((b1 << 2) | (b2 >> 6)) ^ (xn297_lfsr >> 22)));
		XN297_unscramble_crc(b1);
	}
	crc16_update((uint8_t)((SH(pcf_size + 1) ^ (xn297_lfsr >> 24)) & 0xc0), 2);
	if (!xn297_crc)
		return pcf_size;
	crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
	uint16_t crcxored = (uint16_t)((SH(pcf_size + 1) << 10) | (SH(pcf_size + 2) << 2) | (SH(pcf_size + 3) >> 6));
	if (crc == crcxored)
		return pcf_size;
	return 255;
}

static uint8_t shadow_cand(uint8_t *msg, uint8_t len)
{
	uint8_t pcf_size;
	uint8_t cap = len;
	int refused = 0;
	if (xn297_crc && cap > 28) {
		cap = 28;
		refused = 1;
	} else if (!xn297_crc && cap > 30) {
		cap = 30;
		refused = 1;
	}
	shadow_receive(cap);
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	pcf_size = XN297_unscramble_crc(SH(0)) >> 1;
	if (refused || pcf_size > 32 || pcf_size > len)
		return 255;
	for (uint8_t i = 0; i < pcf_size; i++) {
		uint8_t b1 = SH(i + 1);
		uint8_t b2 = SH(i + 2);
		if (i >= len)
			sh_bad_write++;
		msg[i] = bit_reverse((uint8_t)(((b1 << 2) | (b2 >> 6)) ^ (xn297_lfsr >> 22)));
		XN297_unscramble_crc(b1);
	}
	crc16_update((uint8_t)((SH(pcf_size + 1) ^ (xn297_lfsr >> 24)) & 0xc0), 2);
	if (!xn297_crc)
		return pcf_size;
	crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
	uint16_t crcxored = (uint16_t)((SH(pcf_size + 1) << 10) | (SH(pcf_size + 2) << 2) | (SH(pcf_size + 3) >> 6));
	if (crc == crcxored)
		return pcf_size;
	return 255;
}

static uint8_t shadow_hopdiag(uint8_t *pid, uint8_t *msg)
{
	shadow_receive(1);
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	uint8_t pcf = XN297_unscramble_crc(SH(0));
	uint8_t pcf_size = pcf >> 1;
	*pid = (uint8_t)(((pcf & 1) << 1) | (((SH(1) ^ (xn297_lfsr >> 24)) >> 7) & 1));
	if (pcf_size > 1)
		return 255;
	for (uint8_t i = 0; i < pcf_size; i++) {
		uint8_t b1 = SH(i + 1);
		uint8_t b2 = SH(i + 2);
		msg[i] = bit_reverse((uint8_t)(((b1 << 2) | (b2 >> 6)) ^ (xn297_lfsr >> 22)));
		XN297_unscramble_crc(b1);
	}
	crc16_update((uint8_t)((SH(pcf_size + 1) ^ (xn297_lfsr >> 24)) & 0xc0), 2);
	if (!xn297_crc)
		return pcf_size;
	crc = (uint16_t)(~crc ^ (xn297_lfsr >> 14));
	uint16_t crcxored = (uint16_t)((SH(pcf_size + 1) << 10) | (SH(pcf_size + 2) << 2) | (SH(pcf_size + 3) >> 6));
	return crc == crcxored ? pcf_size : 255;
}

/* ---- fixtures ---- */

static const uint8_t ADDR5[5] = {0xC7, 0x95, 0x3C, 0xBB, 0xA5};

static void set_addr(const uint8_t *addr, uint8_t n)
{
	xn297_addr_len = n;
	memcpy(xn297_tx_addr, addr, n);
	crc16_polynomial = 0x1021;
	XN297_scramble_init();
	for (uint8_t i = n; i--;)
		xn297_rx_addr[i] = (uint8_t)(addr[i] ^ XN297_scramble_byte());
}

static void forge_pcf(uint8_t pcf_size)
{
	/* On-air PCF byte only. Remaining pipe bytes are 0x00 from the radio
	 * stub when the reader asks for them, else the poison fill. */
	uint8_t scratch[8];
	crc = 0xFFFF;
	XN297_scramble_init();
	for (uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_crc_scramble(xn297_tx_addr[xn297_addr_len - i - 1]);
	air[0] = XN297_crc_scramble((uint8_t)(pcf_size << 1));
	memset(air + 1, 0x00, sizeof air - 1);
	air_len = 1;
	(void)scratch;
}

static void fill_pattern(uint8_t *m, int n, uint8_t seed)
{
	for (int i = 0; i < n; i++)
		m[i] = (uint8_t)(seed + i * 17);
}

static int child_call(int which, uint8_t len, uint8_t poison)
{
	pid_t p = fork();
	if (p < 0) {
		perror("fork");
		return -1;
	}
	if (p == 0) {
		int dn = open("/dev/null", O_WRONLY);
		if (dn >= 0) {
			dup2(dn, 2);
			close(dn);
		}
		uint8_t msg[48];
		uint8_t pidb = 0;
		memset(msg, 0xEE, sizeof msg);
		usa_d_poison = poison;
		uint8_t r;
		if (which == 0)
			r = XN297_ReadEnhancedPayload(msg, len);
		else if (which == 1)
			r = XN297_ReadEnhancedPayload_cand(msg, len);
		else
			r = F35_hd_read(&pidb, msg);
		_exit(r);
	}
	int st = 0;
	waitpid(p, &st, 0);
	if (WIFEXITED(st))
		return WEXITSTATUS(st);
	return -1; /* signal, including ASan abort */
}

static void test_roundtrip(void)
{
	const uint8_t lens[] = {0, 1, 3, 6, 8, 10, 12, 15, 16};
	const int alens[] = {5, 4, 3};
	int rf, crc_en, scr, ai, li;
	uint8_t addr[5];

	memcpy(addr, ADDR5, 5);
	for (rf = 0; rf < 2; rf++)
	for (crc_en = 0; crc_en < 2; crc_en++)
	for (scr = 0; scr < 2; scr++)
	for (ai = 0; ai < 3; ai++)
	for (li = 0; li < (int)(sizeof lens); li++) {
		uint8_t n = lens[li];
		/* addr 3 + NRF inserts 0x55; payload+crc must still fit TX buf[32].
		 * 28-byte payload with CRC is near the writer's own 32-byte buf.
		 * Skip combinations the writer cannot pack (not the bug under test). */
		if (n > 24 && ai == 2)
			continue;
		uint8_t src[32], a[48], b[48], s[48];
		char tag[96];
		fill_pattern(src, n, 0x11);
		xn297_rf = rf;
		xn297_crc = crc_en;
		xn297_scramble_enabled = scr;
		xn297_pid = 0;
		set_addr(addr, (uint8_t)alens[ai]);
		XN297_WriteEnhancedPayload(src, n, 0);
		if (usa_d_crc_off_dropped && air_len < (int)sizeof air)
			air[air_len++] = usa_d_crc_off_tail; /* reader tests use a complete frame */
		usa_d_poison = 0xA5;
		memset(a, 0xEE, sizeof a);
		memset(b, 0xEE, sizeof b);
		memset(s, 0xEE, sizeof s);
		uint8_t rs = XN297_ReadEnhancedPayload(a, n);
		uint8_t rc = XN297_ReadEnhancedPayload_cand(b, n);
		uint8_t rh = shadow_stock(s, n);
		snprintf(tag, sizeof tag, "rt rf=%d crc=%d scr=%d alen=%d n=%u", rf, crc_en, scr, alens[ai], n);
		if (rs != n || rc != n || rh != n || sh_bad_read || sh_bad_write ||
		    memcmp(a, src, n) || memcmp(b, src, n) || memcmp(s, src, n)) {
			char bmsg[180];
			snprintf(bmsg, sizeof bmsg, "%s stock=%u cand=%u sh=%u bad_r=%d bad_w=%d",
				tag, rs, rc, rh, sh_bad_read, sh_bad_write);
			fail(bmsg);
		}
		/* bytes past the returned length stay untouched */
		if (n < 48 && (a[n] != 0xEE || b[n] != 0xEE))
			fail("roundtrip wrote past pcf_size");
	}
	printf("roundtrip combinations checked (failures so far %d)\n", failures);
}

static void test_shorter_than_requested(void)
{
	/* SGF22: request 12, packet is 3. REALACC: request 6, packet is 3.
	 * XERALL: request 10, packet is 0. Candidate must keep these. */
	struct { uint8_t pkt, req; const char *name; } c[] = {
		{3, 12, "SGF22"},
		{3, 6, "REALACC"},
		{0, 10, "XERALL"},
		{1, 15, "shorter-1-in-15"},
	};
	for (unsigned i = 0; i < sizeof c / sizeof c[0]; i++) {
		uint8_t src[16], a[48], b[48];
		fill_pattern(src, c[i].pkt, 0x40);
		xn297_rf = XN297_NRF;
		xn297_crc = 1;
		xn297_scramble_enabled = 1;
		xn297_pid = 1;
		set_addr(ADDR5, 5);
		XN297_WriteEnhancedPayload(src, c[i].pkt, 0);
		usa_d_poison = 0xA5;
		memset(a, 0xEE, sizeof a);
		memset(b, 0xEE, sizeof b);
		uint8_t rs = XN297_ReadEnhancedPayload(a, c[i].req);
		uint8_t rc = XN297_ReadEnhancedPayload_cand(b, c[i].req);
		shadow_stock(a, c[i].req);
		if (rs != c[i].pkt || rc != c[i].pkt || memcmp(a, src, c[i].pkt) || memcmp(b, src, c[i].pkt) || sh_bad_read) {
			char m[120];
			snprintf(m, sizeof m, "%s shorter stock=%u cand=%u bad=%d", c[i].name, rs, rc, sh_bad_read);
			fail(m);
		} else {
			printf("shorter %s pkt=%u req=%u -> %u (both)\n", c[i].name, c[i].pkt, c[i].req, rs);
		}
	}
}

static void test_bad_crc_still_writes(void)
{
	/* Equal-length CRC failure writes the payload first, then returns 255.
	 * OMP's salvage path reads those bytes. Both stock and the candidate
	 * must keep that for a PCF that fits. */
	uint8_t src[16], a[48], b[48];
	fill_pattern(src, 16, 0x20);
	xn297_rf = XN297_NRF;
	xn297_crc = 1;
	xn297_scramble_enabled = 1;
	xn297_pid = 0;
	set_addr(ADDR5, 5);
	XN297_WriteEnhancedPayload(src, 16, 0);
	if (air_len > 0)
		air[air_len - 1] ^= 0xFF;
	usa_d_poison = 0xA5;
	memset(a, 0xEE, sizeof a);
	memset(b, 0xEE, sizeof b);
	uint8_t rs = XN297_ReadEnhancedPayload(a, 16);
	uint8_t rc = XN297_ReadEnhancedPayload_cand(b, 16);
	if (rs != 255 || rc != 255 || memcmp(a, src, 16) || memcmp(b, src, 16))
		fail("equal-length bad CRC should return 255 after writing the payload");
	else
		printf("bad-crc equal length: both return 255 and wrote 16 payload bytes\n");
}

static void test_oversize_contract(void)
{
	/* A valid 9-byte enhanced frame, read with a request of 8. The pipe
	 * copy is 12 bytes (indexes 0..11). The CRC's last two bits live at
	 * index 12, which the copy does not contain. Stock's accept/reject
	 * follows that uninitialized byte, and it has already stored msg[8].
	 * The candidate returns 255 and does not write. Asking for 9 accepts. */
	const uint8_t req = 8;
	uint8_t src[16], msg[48], fit_a[48], fit_b[48];
	fill_pattern(src, req + 1, 0x31);
	xn297_rf = XN297_NRF;
	xn297_crc = 1;
	xn297_scramble_enabled = 1;
	xn297_pid = 0;
	set_addr(ADDR5, 5);
	XN297_WriteEnhancedPayload(src, (uint8_t)(req + 1), 0);
	int full = air_len;
	air_len = req + 4; /* indexes 0..req+3 only; index req+4 stays poison */

	int accepted = 0, rejected = 0;
	for (int top = 0; top < 4; top++) {
		usa_d_poison = (uint8_t)(top << 6);
		memset(msg, 0xEE, sizeof msg);
		uint8_t r = XN297_ReadEnhancedPayload(msg, req);
		if (r == req + 1)
			accepted++;
		else if (r == 255)
			rejected++;
		if (msg[req] == 0xEE)
			fail("stock did not write msg[len] before the CRC test");
	}
	printf("oversize valid pcf=%u copy=%d (full air %d): stock accept %d reject %d\n",
		req + 1, req + 4, full, accepted, rejected);
	if (accepted == 0 || rejected == 0)
		fail("stock accept/reject should follow the uncopied CRC bits");

	usa_d_poison = 0xA5;
	memset(msg, 0xEE, sizeof msg);
	uint8_t k = XN297_ReadEnhancedPayload_cand(msg, req);
	int untouched = 1;
	for (int i = 0; i < 48; i++)
		if (msg[i] != 0xEE)
			untouched = 0;
	if (k != 255 || !untouched)
		fail("candidate should return 255 and leave msg untouched");

	air_len = full;
	memset(fit_a, 0xEE, sizeof fit_a);
	memset(fit_b, 0xEE, sizeof fit_b);
	uint8_t rs = XN297_ReadEnhancedPayload(fit_a, (uint8_t)(req + 1));
	uint8_t rc = XN297_ReadEnhancedPayload_cand(fit_b, (uint8_t)(req + 1));
	if (rs != req + 1 || rc != req + 1 || memcmp(fit_a, src, req + 1) || memcmp(fit_b, src, req + 1))
		fail("the same packet requested at its own length should succeed");
	else
		printf("same %u-byte packet at its own length: both return %u\n", req + 1, rs);

	air_len = req + 4;
	shadow_stock(msg, req);
	if (!sh_bad_read)
		fail("stock shadow did not flag the uncopied CRC byte");
	int stock_bad = sh_bad_read;
	int stock_max = sh_max_read;
	shadow_cand(msg, req);
	if (sh_bad_read || sh_bad_write)
		fail("candidate shadow touched an uncopied or past-len index");
	printf("shadow stock bad_read=%d max_index=%d; candidate clean\n", stock_bad, stock_max);
}

static void test_matrix(void)
{
	int stock_bad = 0, cand_bad = 0, stock_cases = 0, cand_cases = 0;
	int recv_oob = 0;
	xn297_rf = XN297_NRF;
	xn297_scramble_enabled = 1;
	set_addr(ADDR5, 5);
	const int lens[] = {0, 1, 3, 6, 8, 10, 12, 15, 16, 28, 29, 32};
	for (int crc_en = 0; crc_en < 2; crc_en++) {
		xn297_crc = crc_en;
		for (unsigned li = 0; li < sizeof lens / sizeof lens[0]; li++) {
			uint8_t len = (uint8_t)lens[li];
			for (int pcf = 0; pcf <= 63; pcf++) {
				uint8_t msg[40];
				forge_pcf((uint8_t)pcf);
				/* re-forge after set? forge uses tx addr already set */
				forge_pcf((uint8_t)pcf);
				memset(msg, 0xEE, sizeof msg);
				uint8_t rc = shadow_cand(msg, len);
				cand_cases++;
				if (sh_bad_read || (sh_bad_write && pcf <= 32))
					cand_bad++;
				int copied = crc_en ? len + 4 : len + 2;
				int expect_reject = (pcf > len) || (pcf > 32) || (crc_en && len > 28) || (!crc_en && len > 30);
				if (expect_reject && rc != 255)
					cand_bad++;
				if (!expect_reject && pcf <= 32 && sh_bad_read)
					cand_bad++;

				if (copied <= 32 && pcf <= 28) {
					memset(msg, 0xEE, sizeof msg);
					shadow_stock(msg, len);
					stock_cases++;
					int over = (pcf <= 32 && pcf > len);
					if (over && !sh_bad_read)
						stock_bad++;
					if (!over && sh_bad_read)
						stock_bad++;
				}
				if (copied > 32)
					recv_oob++;
			}
		}
	}
	printf("matrix candidate cases=%d violations=%d\n", cand_cases, cand_bad);
	printf("matrix stock in-bounds cases=%d misclassified=%d\n", stock_cases, stock_bad);
	printf("matrix note: receive asks for >32 bytes in %d cells (stock stack write); not executed here\n", recv_oob);
	if (cand_bad || stock_bad)
		fail("PCF 0..63 matrix");
}

static void test_hopdiag(void)
{
	uint8_t src[4], msg[8], msg2[8];
	uint8_t pid = 0, pid2 = 0;
	xn297_rf = XN297_NRF;
	xn297_crc = 1;
	xn297_scramble_enabled = 1;
	set_addr(ADDR5, 5);

	for (uint8_t n = 0; n <= 3; n++) {
		fill_pattern(src, n, 0x70);
		xn297_pid = 2;
		XN297_WriteEnhancedPayload(src, n, 0);
		usa_d_poison = 0xA5;
		memset(msg, 0xEE, sizeof msg);
		uint8_t r1 = F35_hd_read(&pid, msg);
		usa_d_poison = 0x5A;
		memset(msg2, 0xEE, sizeof msg2);
		uint8_t r2 = F35_hd_read(&pid2, msg2);
		shadow_hopdiag(&pid, msg);
		int want = (n <= 1) ? n : 255;
		printf("hopdiag pkt=%u -> %u/%u poison-stable=%d shadow_bad=%d\n", n, r1, r2, r1 == r2, sh_bad_read);
		if (r1 != want || r2 != want || sh_bad_read)
			fail("hopdiag bound");
		if (n <= 1 && memcmp(msg, src, n))
			fail("hopdiag payload mismatch");
	}
	/* A 3-byte SGF22 telemetry packet is valid for the shared reader at
	 * len=12 and is rejected by the 1-byte HOPDIAG limit. */
	printf("hopdiag rejects a 3-byte payload; that limit is not the general fix\n");
}

static void test_asan_deaths(void)
{
	struct { int which; uint8_t pcf; uint8_t len; int expect_die; const char *name; } t[] = {
		{0, 29, 16, 1, "stock pcf 29"},
		{0, 31, 16, 1, "stock pcf 31"},
		{0, 32, 16, 1, "stock pcf 32"},
		{0, 40, 16, 0, "stock pcf 40 early return"}, /* >32 returns before the loop; 40>>1 wait pcf is the SIZE */
		{1, 29, 16, 0, "cand pcf 29"},
		{1, 32, 16, 0, "cand pcf 32"},
		{0, 0, 29, 1, "stock len 29 receive overrun"},
		{1, 0, 29, 0, "cand len 29 capped"},
		{2, 32, 1, 0, "hopdiag pcf 32"},
	};
	/* pcf 40: forge_pcf(40), 40<=63, pcf_size=40>32, stock returns 255
	 * after reading only buffer[0]. Must NOT die. */
	xn297_rf = XN297_NRF;
	xn297_crc = 1;
	xn297_scramble_enabled = 1;
	set_addr(ADDR5, 5);
	for (unsigned i = 0; i < sizeof t / sizeof t[0]; i++) {
		if (t[i].which == 2) {
			/* build a real-ish first byte claiming this size, hopdiag reads len=1 */
			forge_pcf(t[i].pcf);
		} else if (t[i].len == 29 && t[i].pcf == 0) {
			uint8_t src[4] = {1, 2, 3, 4};
			xn297_pid = 0;
			XN297_WriteEnhancedPayload(src, 4, 0);
		} else {
			forge_pcf(t[i].pcf);
		}
		int rc = child_call(t[i].which, t[i].len, 0xA5);
		int died = rc < 0;
		printf("asan %-28s %s (status %d)\n", t[i].name, died ? "DIED" : "lived", rc);
		if (died != t[i].expect_die) {
			char m[80];
			snprintf(m, sizeof m, "asan expectation %s", t[i].name);
			fail(m);
		}
		if (!died && t[i].which == 1 && rc != 255)
			fail("candidate survived but did not return 255");
	}
}

static void test_crc_off_taint(void)
{
	/* CRC off, pcf > len: the return is the PCF size, but msg bytes at
	 * index >= len include a byte the radio copy never wrote. */
	uint8_t a[16], b[16], c[16];
	xn297_rf = XN297_NRF;
	xn297_crc = 0;
	xn297_scramble_enabled = 0;
	set_addr(ADDR5, 5);
	forge_pcf(5);
	memset(a, 0xEE, sizeof a);
	memset(b, 0xEE, sizeof b);
	memset(c, 0xEE, sizeof c);
	usa_d_poison = 0xA5;
	uint8_t s1 = XN297_ReadEnhancedPayload(a, 2);
	usa_d_poison = 0x5A;
	uint8_t s2 = XN297_ReadEnhancedPayload(b, 2);
	usa_d_poison = 0xA5;
	uint8_t k1 = XN297_ReadEnhancedPayload_cand(c, 2);
	printf("crc-off pcf=5 req=2 stock %u/%u msg[2] %02X/%02X cand %u\n", s1, s2, a[2], b[2], k1);
	if (s1 != 5 || s2 != 5)
		fail("crc-off stock should return the PCF size");
	if (a[2] == b[2])
		fail("crc-off stock msg past len should follow the poison");
	if (k1 != 255 || c[0] != 0xEE)
		fail("crc-off candidate");
	shadow_stock(a, 2);
	if (!sh_bad_read)
		fail("crc-off stock shadow");
	int bad = sh_bad_read;
	shadow_cand(c, 2);
	if (sh_bad_read)
		fail("crc-off candidate shadow");
	printf("crc-off shadow stock bad_read=%d candidate bad_read=0\n", bad);
}

static void test_writer_crc_off_length(void)
{
	/* Upstream SendPayload(buf, last) drops the final staging byte when CRC
	 * is off, because `last` is still an index. No enhanced caller disables
	 * CRC (XN297_CRCDIS is unused). Demonstrated, not part of the RX fix. */
	uint8_t src[4] = {0x11, 0x80, 0x01, 0xC0}; /* top bits set on bytes 1 and 3 */
	uint8_t got[8];
	xn297_rf = XN297_NRF;
	xn297_crc = 0;
	xn297_scramble_enabled = 0;
	xn297_pid = 0;
	set_addr(ADDR5, 5);
	XN297_WriteEnhancedPayload(src, 4, 0);
	usa_d_poison = 0;
	memset(got, 0, sizeof got);
	uint8_t r = XN297_ReadEnhancedPayload(got, 4);
	int truncated = memcmp(got, src, 4) != 0;
	air[air_len++] = usa_d_crc_off_tail;
	memset(got, 0, sizeof got);
	uint8_t r2 = XN297_ReadEnhancedPayload(got, 4);
	printf("crc-off writer: upstream length %s (ret %u); with the dropped byte restored ret %u match %d\n",
		truncated ? "loses payload bits" : "happened to match", r, r2, memcmp(got, src, 4) == 0);
	if (!usa_d_crc_off_dropped || !truncated || r2 != 4 || memcmp(got, src, 4))
		fail("crc-off writer length");
}

int main(void)
{
	printf("USA-D XN297_ReadEnhancedPayload reproduction (upstream bcf063c)\n");
	test_roundtrip();
	test_writer_crc_off_length();
	test_shorter_than_requested();
	test_bad_crc_still_writes();
	test_oversize_contract();
	test_crc_off_taint();
	test_matrix();
	test_hopdiag();
	test_asan_deaths();
	printf("failures %d\n", failures);
	return failures ? 1 : 0;
}
