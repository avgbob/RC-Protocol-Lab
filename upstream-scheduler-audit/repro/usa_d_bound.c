/* Structural model of XN297_ReadEnhancedPayload vs the HOPDIAG F35_hd_read bound.
 * Not a firmware build. Shows which buffer indexes are touched after a read of
 * only the bytes ReceivePayload would copy. */
#include <stdio.h>
#include <stdint.h>

enum { BUF = 32 };

static int max_touched;

static void touch(int i)
{
	if (i > max_touched)
		max_touched = i;
}

/* Mirrors the index pattern. crc_en matches XN297_ReceivePayload's extra +2. */
static int bytes_copied(int len, int crc_en)
{
	int n = len + 2;
	if (crc_en)
		n += 2;
	return n;
}

/* Upstream loop. Returns 0 if every index stays inside the copied prefix. */
static int upstream_overread(int len, int pcf_size, int crc_en)
{
	int n = bytes_copied(len, crc_en);
	int i;
	max_touched = -1;
	if (pcf_size > 32)
		return 0;
	for (i = 0; i < pcf_size; i++) {
		touch(i + 1);
		touch(i + 2);
	}
	touch(pcf_size + 1);
	if (crc_en) {
		touch(pcf_size + 1);
		touch(pcf_size + 2);
		touch(pcf_size + 3);
	}
	return max_touched >= n;
}

/* F35_hd_read: reject pcf_size > 1 before the payload loop and the CRC assembly.
 * The PID nibble still reads buffer[1], which the len==1 copy includes. */
static int hopdiag_overread(int pcf_size, int crc_en)
{
	int n = bytes_copied(1, crc_en);
	max_touched = -1;
	touch(0);
	touch(1);
	if (pcf_size > 1)
		return max_touched >= n;
	for (int i = 0; i < pcf_size; i++) {
		touch(i + 1);
		touch(i + 2);
	}
	touch(pcf_size + 1);
	if (crc_en) {
		touch(pcf_size + 1);
		touch(pcf_size + 2);
		touch(pcf_size + 3);
	}
	return max_touched >= n;
}

/* General bound: reject pcf_size > len before any payload or CRC index. */
static int bounded_overread(int len, int pcf_size, int crc_en)
{
	int n = bytes_copied(len, crc_en);
	max_touched = -1;
	touch(0);
	if (pcf_size > len || pcf_size > 32)
		return max_touched >= n;
	return upstream_overread(len, pcf_size, crc_en);
}

static int expect(const char *name, int got, int want)
{
	if (got == want)
		return 0;
	printf("FAIL %s got %d want %d\n", name, got, want);
	return 1;
}

int main(void)
{
	int fail = 0;
	/* F35 status: CRC on, request 1, air PCF says 2. Copy is 5 bytes (0..4).
	 * CRC assembly reads index pcf_size+3 == 5. */
	printf("copy(len=1,crc=1)=%d\n", bytes_copied(1, 1));
	fail += expect("upstream len1 pcf2", upstream_overread(1, 2, 1), 1);
	fail += expect("upstream len1 pcf1", upstream_overread(1, 1, 1), 0);
	fail += expect("hopdiag pcf2", hopdiag_overread(2, 1), 0);
	fail += expect("hopdiag pcf1", hopdiag_overread(1, 1), 0);
	fail += expect("hopdiag pcf0", hopdiag_overread(0, 1), 0);
	fail += expect("bound len1 pcf2", bounded_overread(1, 2, 1), 0);
	fail += expect("bound len1 pcf1", bounded_overread(1, 1, 1), 0);
	/* A matching length stays inside the copy. A longer PCF does not. */
	fail += expect("upstream len8 pcf8", upstream_overread(8, 8, 1), 0);
	fail += expect("upstream len8 pcf9", upstream_overread(8, 9, 1), 1);
	fail += expect("bound len8 pcf9", bounded_overread(8, 9, 1), 0);
	printf(fail ? "failures %d\n" : "failures 0\n", fail);
	return fail ? 1 : 0;
}
