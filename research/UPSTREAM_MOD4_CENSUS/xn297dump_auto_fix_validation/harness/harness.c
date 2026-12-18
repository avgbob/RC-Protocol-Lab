/* Host harness for XN297Dump AUTO Phase 3.
 * The Phase 3 code ('case 3:' .. 'case 4:') and XN297Dump_overflow() are #included
 * verbatim from each source variant (see extract.py); only the radio, timer and debug
 * output are simulated here.  Build: gcc -DVARIANT=base|fixA|fixB|fixAB
 *
 * Timer model: TIM2 at 2 MHz (72 MHz / (35+1)), TCNT1 = low 16 bits, UIF set on wrap.
 * Main loop model (XN297Dump_callback while(1)): one pass = L_us microseconds, then
 * scan_counter++ and XN297Dump_overflow(), as in the real loop.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

typedef uint8_t boolean;
#define TIMER_SR_UIF 1u
#define TXRX_OFF 0
#define RX_EN 1
#define NRF24L01_09_CD 9
#define XN297DUMP_PERIOD_SLOW_SCAN 100000   /* same values as the .ino */
#define XN297DUMP_MAX_PACKET 50
#define XN297DUMP_MAX_RF_CHANNEL 84
#define SENT 0xFFFFFFFFu

struct tim { volatile uint32_t SR; } tim2;
#define TIMER2_BASE (&tim2)
static uint64_t clk;                       /* 0.5 us ticks */
#define TCNT1 ((uint16_t)clk)

uint8_t phase, packet_count, packet_length = 10, hopping_frequency_no, rf_ch_num;
uint8_t hopping_frequency[78], packet[50];
boolean enhanced = 0;
uint16_t timeH;
uint32_t scan_counter;
static uint32_t sim_time, *time_rf;
static uint8_t compare_channel;
#define time sim_time

/* ---- debug capture ---- */
static char out[1 << 16]; static size_t outn;
static uint32_t snap[256]; static int snap_ok;
static int omitted_at_free;
static void vput(const char *fmt, va_list ap, int nl) {
    char f[256]; size_t k = 0;            /* "%5lu" -> "%5u": uint32_t on a 64-bit host */
    for (const char *p = fmt; *p && k < sizeof f - 1; p++) { if (p[0] == 'l' && p[1] == 'u') continue; f[k++] = *p; }
    f[k] = 0;
    outn += vsnprintf(out + outn, sizeof out - outn, f, ap);
    if (nl && outn < sizeof out - 1) out[outn++] = '\n';
    out[outn] = 0;
}
static void debug(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vput(fmt, ap, 0); va_end(ap); }
static void debugln(const char *fmt, ...) {
    if (strstr(fmt, "Channel order:")) { memcpy(snap, time_rf, rf_ch_num * 4); snap_ok = 1; }
    va_list ap; va_start(ap, fmt); vput(fmt, ap, 1); va_end(ap);
}
static void harness_free(void *p) {
    if (p == time_rf) { omitted_at_free = 0; for (int i = 0; i < rf_ch_num; i++) if (time_rf[i] != SENT) omitted_at_free++; }
    free(p);
}
#define free harness_free

/* ---- radio model ---- */
static int tuned = -1, rx_flag;
static uint8_t XN297_IsRX(void) { return rx_flag; }
static uint8_t NRF24L01_ReadReg(uint8_t r) { (void)r; return 1; }
static uint8_t XN297_ReadPayload(uint8_t *p, uint8_t l) { (void)p; (void)l; return 1; }
static uint8_t XN297_ReadEnhancedPayload(uint8_t *p, uint8_t l) { (void)p; (void)l; return 0; }
static void XN297_RFChannel(uint8_t c) { tuned = c; }
static void XN297_SetTxRxMode(uint8_t m) { if (m == TXRX_OFF) rx_flag = 0; }

#define STR2(x) #x
#define STR(x) STR2(x)
#include STR(OVERFLOW_INC)

static void step(void) {
    switch (phase) {
#include STR(CASE3_INC)
    }
}

/* ---- summary-loop-only entry point (for exhaustive table tests) ---- */
static int sum_ch[256], sum_n;
static void summary_only(uint8_t n, const uint32_t *tab) {
    uint8_t next = 0; (void)next;
    rf_ch_num = n;
    time_rf = malloc((n ? n : 1) * 4);     /* n==0: one slot, see report */
    memcpy(time_rf, tab, (n ? n : 1) * 4);
    for (int i = 0; i < n; i++) hopping_frequency[i] = i;
    outn = 0; out[0] = 0;
#include STR(SUMMARY_INC)
    sum_n = 0;
    for (char *p = out; *p;) { int ch; unsigned t; if (sscanf(p, "%d: %uus", &ch, &t) == 2) sum_ch[sum_n++] = ch; p = strchr(p, '\n'); if (!p) break; p++; }
    omitted_at_free = 0; for (int i = 0; i < n; i++) if (time_rf[i] != SENT) omitted_at_free++;
    free(time_rf); time_rf = NULL;
}

/* ---- deterministic RNG ---- */
static uint64_t rs = 88172645463325252ull;
static uint32_t rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (uint32_t)rs; }
static double frand(void) { return (rnd() >> 8) / 16777216.0; }

/* ---- one Phase 3 run ---- */
typedef struct {
    int N, seq[16];          /* transmitter hop sequence (channel numbers) */
    double P_us;             /* packet period */
    double off_us;           /* first packet time */
    double loss[128];        /* per channel loss probability */
    int nk, kept[16];        /* Phase 3 channel table (ascending, as Phase 2 builds it) */
    int cmp;                 /* compare_channel index */
    double L_us;             /* one pass of the busy loop */
    int start_pc;            /* packet_count left over when Phase 3 starts (always 0 upstream) */
} scen_t;

typedef struct {
    int done, nprint, print_ch[64]; unsigned print_t[64];
    int evennz, omitted, contaminated, inflated, wrong_order, dup, unsorted, timeouts_odd, timeouts;
} res_t;

static double true_delta(const scen_t *s, int ch) {
    int pc = -1, px = -1;
    for (int k = 0; k < s->N; k++) { if (s->seq[k] == s->kept[s->cmp]) pc = k; if (s->seq[k] == ch) px = k; }
    if (px < 0 || pc < 0) return -1;
    int d = (px - pc + s->N) % s->N; if (!d) d = s->N;
    return d * s->P_us;
}

static uint64_t loss_seed;
static FILE *difflog;
static res_t run(const scen_t *s, int verbose) {
    res_t r; memset(&r, 0, sizeof r);
    clk = 0; timeH = 0; tim2.SR = 0; outn = 0; out[0] = 0; snap_ok = 0; omitted_at_free = 0;
    rf_ch_num = s->nk; compare_channel = s->cmp;
    for (int i = 0; i < s->nk; i++) hopping_frequency[i] = s->kept[i];
    /* Phase 2 -> 3 transition, same statements as the .ino (unchanged by either fix) */
    time_rf = (uint32_t *)malloc(rf_ch_num * sizeof(sim_time));
    hopping_frequency_no = 0; phase = 3; packet_count = s->start_pc; scan_counter = 0;
    time_rf[hopping_frequency_no] = 0xFFFFFFFF;
    XN297_RFChannel(hopping_frequency[compare_channel]);
    sim_time = (timeH << 16) + TCNT1;
    XN297_SetTxRxMode(TXRX_OFF); XN297_SetTxRxMode(RX_EN);

    uint64_t Lt = (uint64_t)(s->L_us * 2 + 0.5), Pt = (uint64_t)(s->P_us * 2 + 0.5), Ot = (uint64_t)(s->off_us * 2);
    uint64_t k = 0, cap = (uint64_t)(s->nk + 2) * 200004ull;
    for (uint64_t it = 0; it < cap && phase == 3; it++) {
        uint64_t prev = clk; clk += Lt;
        if ((clk >> 16) != (prev >> 16)) tim2.SR |= TIMER_SR_UIF;
        while (Ot + k * Pt <= clk) {
            if (Ot + k * Pt > prev) {
                int ch = s->seq[k % s->N];
                uint64_t h = (k + 1) * 0x9E3779B97F4A7C15ull ^ loss_seed; h ^= h >> 31; h *= 0xBF58476D1CE4E5B9ull; h ^= h >> 29;
                if (ch == tuned && (h >> 11) * (1.0 / 9007199254740992.0) >= s->loss[ch]) rx_flag = 1;
            }
            k++;
        }
        if (scan_counter > XN297DUMP_PERIOD_SLOW_SCAN && phase == 3) { r.timeouts++; if (packet_count & 1) r.timeouts_odd++; else if (packet_count) r.evennz++; }
        step();
        scan_counter++;
        XN297Dump_overflow();
    }
    r.done = (phase == 4);
    r.omitted = omitted_at_free;
    /* parse the printed summary */
    char *p = strstr(out, "Channel order:");
    if (p) {
        p = strchr(p, '\n') + 1;
        int ch; unsigned t;
        while (sscanf(p, "%d: %uus", &ch, &t) == 2 && r.nprint < 64) {
            r.print_ch[r.nprint] = ch; r.print_t[r.nprint++] = t;
            p = strchr(p, '\n'); if (!p) break; p++;
        }
    }
    /* checks (entry 0 is the fixed "compare: 0us" line) */
    for (int i = 2; i < r.nprint; i++) if (r.print_t[i] < r.print_t[i - 1]) r.unsorted = 1;
    int seen[128] = {0};
    for (int i = 1; i < r.nprint; i++) { if (seen[r.print_ch[i]]++) r.dup = 1; }
    /* contamination: a stored minimum below the true interval (tolerance: loop quantisation) */
    if (snap_ok) for (int i = 0; i < s->nk; i++) if (snap[i] != SENT) {
        double td = true_delta(s, s->kept[i]);
        if (td < 0 || snap[i] + 2 * s->L_us + 1 < td) r.contaminated++;
        else if (snap[i] > td + 2 * s->L_us + 1) r.inflated++;   /* lost target packet: a later cycle was timed */
    }
    /* ideal summary: every measured channel, sorted by its TRUE interval */
    if (snap_ok) {
        int idx[16], m = 0;
        for (int i = 0; i < s->nk; i++) if (snap[i] != SENT) idx[m++] = i;
        for (int a = 0; a < m; a++) for (int b = a + 1; b < m; b++) {
            double da = true_delta(s, s->kept[idx[a]]), db = true_delta(s, s->kept[idx[b]]);
            if (db < da || (db == da && idx[b] < idx[a])) { int t = idx[a]; idx[a] = idx[b]; idx[b] = t; }
        }
        if (r.nprint - 1 != m) r.wrong_order = 1;
        else for (int a = 0; a < m; a++) if (r.print_ch[a + 1] != s->kept[idx[a]]) r.wrong_order = 1;
    }
    if (verbose) {
        char *q = strstr(out, "Channel order:"); printf("%s", q ? q - 2 : out);
        if (snap_ok) { printf("stored minima:"); for (int i = 0; i < s->nk; i++) printf(" %d=%s%u", s->kept[i], snap[i] == SENT ? "none/" : "", snap[i] == SENT ? 0 : snap[i]); printf("\n"); }
    }
    if (!r.done) free(time_rf);
    return r;
}

/* ================= tests ================= */
static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("  FAIL: " __VA_ARGS__); printf("\n"); } } while (0)

static void scen_basic(scen_t *s, int N, const int *seq, double P, int cmpch) {
    memset(s, 0, sizeof *s);
    s->N = N; memcpy(s->seq, seq, N * sizeof(int)); s->P_us = P; s->off_us = 123.0; s->L_us = 4;
    /* kept table ascending, like Phase 2's 0..84 scan */
    int t[16]; memcpy(t, seq, N * sizeof(int));
    for (int a = 0; a < N; a++) for (int b = a + 1; b < N; b++) if (t[b] < t[a]) { int x = t[a]; t[a] = t[b]; t[b] = x; }
    s->nk = N; memcpy(s->kept, t, N * sizeof(int));
    for (int i = 0; i < N; i++) if (t[i] == cmpch) s->cmp = i;
}

static void print_res(const char *name, res_t r) {
    printf("  %-34s printed:", name);
    for (int i = 0; i < r.nprint; i++) printf(" %d", r.print_ch[i]);
    printf("  | omitted=%d contaminated=%d wrong=%d dup=%d done=%d\n", r.omitted, r.contaminated, r.wrong_order, r.dup, r.done);
}

int main(int argc, char **argv) {
    const char *V = STR(VARIANT);
    int isA = strstr(V, "A") != NULL, isB = strstr(V, "B") != NULL;
    long trials = argc > 1 ? atol(argv[1]) : 3000;
    if (getenv("DIFFLOG")) difflog = fopen(getenv("DIFFLOG"), "w");
    printf("== variant %s (Fix A %s, Fix B %s)\n", V, isA ? "on" : "off", isB ? "on" : "off");

    /* T1: Fix B deterministic. 4 channels 10,20,30,40, sequence 10-20-30-40, reference 20 (index 1).
       Index 0 (ch 10) has the largest non-self interval. */
    {
        scen_t s; int seq[] = {10, 20, 30, 40}; scen_basic(&s, 4, seq, 4000, 20);
        res_t r = run(&s, 0); print_res("T1 index0 non-reference", r);
        CHECK(r.done && !r.dup && !r.unsorted && !r.contaminated, "T1 invariants");
        if (isB) CHECK(r.omitted == 0 && !r.wrong_order, "T1 fixed: expected full summary");
        else CHECK(r.omitted > 0, "T1 baseline: expected index 0 omitted (defect B)");
    }
    /* T2: index 0 is the reference: unaffected by B except the self entry */
    {
        scen_t s; int seq[] = {10, 20, 30, 40}; scen_basic(&s, 4, seq, 4000, 10);
        res_t r = run(&s, 0); print_res("T2 index0 = reference", r);
        CHECK(r.done && !r.dup && !r.unsorted && !r.contaminated, "T2 invariants");
        if (isB) CHECK(r.omitted == 0 && !r.wrong_order, "T2 fixed full summary");
    }
    /* T3: index 0 smallest interval: unchanged by B */
    {
        scen_t s; int seq[] = {20, 10, 30, 40}; scen_basic(&s, 4, seq, 4000, 20);
        res_t r = run(&s, 0); print_res("T3 index0 smallest", r);
        CHECK(r.done && !r.dup && !r.unsorted && !r.contaminated, "T3 invariants");
    }
    /* T4: Fix A deterministic. 8 channels at 5 ms (40 ms cycle): 25 packets cannot be collected
       inside the ~400 ms window, so every measurement times out; with an odd count, the next
       channel's first sample is bogus. */
    {
        int seq[] = {5, 15, 25, 35, 45, 55, 65, 75};
        int any_cont = 0, any_odd = 0;
        for (int rep = 0; rep < 40; rep++) {
            scen_t s; scen_basic(&s, 8, seq, 5000, 5); s.off_us = 37.0 + rep * 611.0;
            s.L_us = 3.0 + (rep % 9) * 0.5;      /* busy-loop pass time varies, so timeouts fall at varying cycle phase */
            res_t r = run(&s, 0);
            any_cont += r.contaminated > 0; any_odd += r.timeouts_odd > 0;
            CHECK(r.done && !r.dup && !r.unsorted, "T4 invariants rep %d", rep);
            if (isA) CHECK(r.contaminated == 0, "T4 fixed: contamination rep %d", rep);
            if (isA && isB) CHECK(!r.wrong_order && r.omitted == 0, "T4 fixed: order rep %d", rep);
            if (rep == 0) print_res("T4 8ch/40ms cycle (rep 0)", r);
        }
        printf("  T4 40 runs: odd-count timeouts in %d, contaminated summaries in %d\n", any_odd, any_cont);
        if (!isA) CHECK(any_cont > 0, "T4 baseline: expected contamination (defect A)");
    }
    /* T5: one channel never heard in Phase 3 (incomplete timing table) */
    {
        scen_t s; int seq[] = {10, 20, 30, 40}; scen_basic(&s, 4, seq, 4000, 20);
        s.loss[30] = 1.0;
        res_t r = run(&s, 0); print_res("T5 channel 30 silent", r);
        CHECK(r.done && !r.dup && !r.unsorted, "T5 invariants");
        if (isA && isB) CHECK(!r.wrong_order && !r.contaminated && r.omitted == 0, "T5 fixed");
        if (!r.inflated && isB) CHECK(!r.wrong_order, "T5 order");
    }
    /* T6: every channel silent (empty table) */
    {
        scen_t s; int seq[] = {10, 20, 30}; scen_basic(&s, 3, seq, 4000, 20);
        for (int c = 0; c < 128; c++) s.loss[c] = 1.0;
        res_t r = run(&s, 0); print_res("T6 all silent", r);
        CHECK(r.done && r.nprint == 1 && r.omitted == 0, "T6 only the reference line");
    }
    /* T7: one channel; two channels with each as reference */
    {
        scen_t s; int seq1[] = {33}; scen_basic(&s, 1, seq1, 4000, 33);
        res_t r = run(&s, 0); print_res("T7 single channel", r);
        CHECK(r.done && !r.dup && !r.contaminated, "T7 invariants");
        if (isB) CHECK(r.omitted == 0, "T7 fixed");
        int seq2[] = {10, 50};
        for (int ref = 0; ref < 2; ref++) {
            scen_basic(&s, 2, seq2, 4000, seq2[ref]); r = run(&s, 0);
            print_res(ref ? "T7 two channels ref idx1" : "T7 two channels ref idx0", r);
            CHECK(r.done && !r.dup && !r.contaminated, "T7b invariants");
            if (isB) CHECK(r.omitted == 0 && !r.wrong_order, "T7b fixed");
        }
    }
    /* T8: even packet count at timeout must give the same result as before */
    {
        scen_t s; int seq[] = {10, 20, 30, 40}; scen_basic(&s, 4, seq, 4000, 20);
        s.loss[20] = 0.0; s.loss[30] = 0.97;   /* 30: few pairs, likely timeouts */
        res_t r = run(&s, 0); print_res("T8 lossy ch30", r);
        CHECK(r.done && !r.dup && !r.unsorted, "T8 invariants");
    }

    /* Monte Carlo: random sequences 1..8 channels, random reference, periods, loss, phase */
    long n_infl = 0, n_odd = 0, n_cont = 0, n_omit = 0, n_wrong = 0, n_dup = 0, n_uns = 0, n_hang = 0, n_ref0 = 0, n_ref0_omit = 0;
    for (long t = 0; t < trials; t++) {
        scen_t s; memset(&s, 0, sizeof s);
        int N = 1 + rnd() % 8, used[85] = {0}, seq[16];
        for (int i = 0; i < N; i++) { int c; do c = rnd() % 84; while (used[c]); used[c] = 1; seq[i] = c; }
        scen_basic(&s, N, seq, 1000 + rnd() % 9000, seq[rnd() % N]);
        s.off_us = frand() * s.P_us * N; s.L_us = 2 + rnd() % 6;
        for (int i = 0; i < N; i++) s.loss[seq[i]] = (rnd() % 4 == 0) ? frand() * 0.9 : 0.0;
        if (rnd() % 40 == 0) s.loss[seq[rnd() % N]] = 1.0;
        loss_seed = rnd() | ((uint64_t)rnd() << 32);
        res_t r = run(&s, 0);
        if (difflog) { unsigned long hsh = 5381; for (size_t q = 0; q < outn; q++) hsh = hsh * 33 + (unsigned char)out[q];
            fprintf(difflog, "%ld %d %d %d %lx %d\n", t, r.timeouts_odd > 0, r.omitted > 0, s.cmp, hsh, r.evennz > 0); }
        n_hang += !r.done; n_odd += r.timeouts_odd > 0; n_cont += r.contaminated > 0; n_omit += r.omitted > 0;
        if (!r.contaminated && !r.inflated) n_wrong += r.wrong_order; else n_infl += r.inflated > 0;
        n_dup += r.dup; n_uns += r.unsorted;
        if (s.cmp == 0) { n_ref0++; n_ref0_omit += r.omitted > 0; }
    }
    printf("  Monte Carlo %ld runs: runs with odd-count timeout %ld | contaminated %ld | omitted entry %ld | "
           "loss-inflated minimum %ld | summary != true order (accurate minima) %ld | duplicates %ld | unsorted print %ld | not finished %ld | ref=index0 runs %ld (omission %ld)\n",
           trials, n_odd, n_cont, n_omit, n_infl, n_wrong, n_dup, n_uns, n_hang, n_ref0, n_ref0_omit);
    CHECK(n_hang == 0 && n_dup == 0 && n_uns == 0, "MC invariants");
    if (isA) CHECK(n_cont == 0, "MC fixed A: contamination");
    if (isB) CHECK(n_omit == 0, "MC fixed B: omission");
    if (isA && isB) CHECK(n_wrong == 0, "MC fixed A+B: summary order");

    /* Exhaustive summary-loop tables: n = 1..6, entries from {none,1,2,3} */
    long tables = 0, t_omit = 0, t_bad = 0;
    for (int n = 1; n <= 6; n++) {
        long combos = 1; for (int i = 0; i < n; i++) combos *= 4;
        for (long c = 0; c < combos; c++) {
            uint32_t tab[8]; long x = c; int valid = 0;
            for (int i = 0; i < n; i++) { int v = x % 4; x /= 4; tab[i] = v ? (uint32_t)v * 1000 : SENT; valid += v != 0; }
            summary_only(n, tab); tables++;
            int bad = (sum_n != valid);
            int seen[8] = {0};
            for (int i = 0; i < sum_n; i++) { if (seen[sum_ch[i]]++) bad = 1; if (tab[sum_ch[i]] == SENT) bad = 1;
                if (i > 0 && tab[sum_ch[i]] < tab[sum_ch[i - 1]]) bad = 1; }
            t_omit += omitted_at_free > 0; t_bad += bad;
        }
    }
    printf("  Exhaustive summary tables: %ld tables, with an omitted entry %ld, incorrect %ld\n", tables, t_omit, t_bad);
    if (isB) CHECK(t_bad == 0 && t_omit == 0, "exhaustive fixed");
    else CHECK(t_omit > 0, "exhaustive baseline should show omissions");

    printf("== %s: %s (%d failed checks)\n", V, fails ? "FAILURES" : "all expected outcomes", fails);
    return fails ? 1 : 0;
}
