/* Independent host model of the upstream MULTI scheduler critical section.
 *
 * Source of the decision, not a copy of the firmware:
 *   pascallanger/DIY-Multiprotocol-TX-Module
 *   HEAD bcf063c45aa8204437ae3fbd6a1633e03b2aaad1 (2026-12-21)
 *   Multiprotocol/Multiprotocol.ino loop(), the STM32/AVR/XMEGA block that
 *   does OCR1A += next_callback, clears the compare flag, then
 *   diff = OCR1A - TCNT1, and treats only
 *   (diff & 0x8000) && !(next_callback & 0x8000) as already due.
 *
 * Timer: 16-bit free-running counter, 1 tick = 0.5 us (2 MHz), ARR = 0xFFFF.
 * One tick = 36 CPU cycles at 72 MHz with PSC = 35 (STM32F103). The same
 * 0.5 us tick is configured on AVR (CS11) and XMEGA (event prescale 16).
 *
 * Two flag models, deliberately separate:
 *   EDGE  CC1IF sets only when CNT increments onto CCR.
 *         Writing CCR equal to CNT does not set it. Clearing it sticks.
 *   LEVEL CC1IF is reasserted on every cycle while CNT == CCR, including
 *         immediately after a software clear or a CCR write.
 * The reference manual does not decide between these. See TIMER_SEMANTICS.md.
 *
 * Build: gcc -std=c11 -Wall -Wextra -O2 -o scheduler_host scheduler_host.c
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

enum { TICK_CYCLES = 36, MOD = 65536 };

typedef enum { SEM_EDGE = 0, SEM_LEVEL = 1 } Sem;
typedef enum { POL_STOCK = 0, POL_TFIX = 1, POL_ELAPSED = 2 } Pol;

typedef struct {
    uint32_t cycles;   /* absolute CPU cycles */
    uint16_t ccr;
    int flag;
    Sem sem;
} Tim;

static uint16_t t_cnt(const Tim *t)
{
    return (uint16_t)((t->cycles / TICK_CYCLES) & 0xFFFF);
}

static void t_note_edge(Tim *t, uint16_t previous, uint16_t now)
{
    /* Called when CNT has just become `now` (one or more ticks). */
    if (t->sem == SEM_EDGE) {
        /* A match exists if CCR lies in (previous, now] on the tick ring.
         * For a single tick this is now == ccr. For a multi-tick jump used
         * only by the wait-skip, walk is done one tick at a time. */
        (void)previous;
        if (now == t->ccr)
            t->flag = 1;
    } else if (now == t->ccr) {
        t->flag = 1;
    }
}

static void t_advance(Tim *t, uint32_t ncycles)
{
    uint32_t left = ncycles;
    while (left) {
        uint32_t phase = t->cycles % TICK_CYCLES;
        uint32_t room = TICK_CYCLES - phase;
        uint32_t step = left < room ? left : room;
        uint16_t before = t_cnt(t);
        t->cycles += step;
        left -= step;
        if ((t->cycles % TICK_CYCLES) == 0) {
            uint16_t now = t_cnt(t);
            t_note_edge(t, before, now);
        }
        if (t->sem == SEM_LEVEL && t_cnt(t) == t->ccr)
            t->flag = 1;
    }
}

static void t_write_ccr(Tim *t, uint16_t v)
{
    t->ccr = v;
    if (t->sem == SEM_LEVEL && t_cnt(t) == t->ccr)
        t->flag = 1;
}

static void t_clear(Tim *t)
{
    t->flag = 0;
    if (t->sem == SEM_LEVEL && t_cnt(t) == t->ccr)
        t->flag = 1;
}

/* What upstream actually schedules: uint16_t next = (uint16_t)(us << 1)
 * after the usual integer promotion of the uint16 return value. */
static uint16_t ticks_from_us(uint16_t us)
{
    return (uint16_t)(us << 1);
}

typedef struct {
    int late;             /* took the immediate path */
    int lost;             /* waited >= 60000 ticks for a flag that should have been soon */
    uint32_t interval;    /* ticks from this callback entry to the next entry */
    uint16_t diff;
    int flag_at_decision;
} Step;

/* One callback of `work_us` plus an optional extra cycle bias, then reschedule
 * `period_us` (the value remote_callback returned). */
static Step schedule_once(Tim *t, uint16_t period_us, uint32_t work_us, uint32_t bias_cycles, Pol pol)
{
    Step s;
    uint16_t period = ticks_from_us(period_us);
    uint16_t old = t->ccr;
    uint32_t start_tick = t->cycles / TICK_CYCLES;
    memset(&s, 0, sizeof s);

    t_advance(t, work_us * 2u * TICK_CYCLES + bias_cycles);

    uint16_t now = t_cnt(t);
    uint16_t elapsed = (uint16_t)(now - old);
    int overrun = period != 0 && elapsed >= period;

    if (pol == POL_STOCK) {
        /* Upstream order: update compare, then clear the flag, then sample. */
        t_write_ccr(t, (uint16_t)(old + period));
        t_advance(t, 2);              /* movw #0x1E5D between the two stores */
        t_clear(t);
        t_advance(t, 4);              /* two ldr + sub + uxth before diff is used */
        s.diff = (uint16_t)(t->ccr - t_cnt(t));
        s.flag_at_decision = t->flag;
        s.late = (s.diff & 0x8000) && !(period & 0x8000);
    } else if (pol == POL_TFIX) {
        /* Clear the previous flag before publishing the new compare.
         * diff == 0 is already due (the stock test misses it). */
        t_clear(t);
        t_advance(t, 2);
        t_write_ccr(t, (uint16_t)(old + period));
        t_advance(t, 4);
        s.diff = (uint16_t)(t->ccr - t_cnt(t));
        s.flag_at_decision = t->flag;
        s.late = ((s.diff & 0x8000) && !(period & 0x8000)) || s.diff == 0;
    } else {
        /* Separate candidate for a long-period overrun.
         * elapsed is the unsigned tick distance since the previous deadline.
         * A callback shorter than one revolution cannot wrap elapsed. */
        t_clear(t);
        t_advance(t, 2);
        t_write_ccr(t, (uint16_t)(old + period));
        t_advance(t, 4);
        s.diff = (uint16_t)(t->ccr - t_cnt(t));
        s.flag_at_decision = t->flag;
        s.late = overrun || s.diff == 0 || ((s.diff & 0x8000) && !(period & 0x8000));
    }

    if (!s.late) {
        uint32_t waited = 0;
        /* Poll. Jumping is illegal: the flag must be observed by stepping. */
        while (!t->flag && waited < 70000) {
            t_advance(t, TICK_CYCLES);
            waited++;
        }
        if (waited >= 60000)
            s.lost = 1;
    }

    s.interval = (uint32_t)((t->cycles / TICK_CYCLES) - start_tick);
    return s;
}

static void arm_at_match(Tim *t, Sem sem, uint16_t cnt)
{
    memset(t, 0, sizeof *t);
    t->sem = sem;
    /* CNT has just incremented onto the previous compare. Phase = 0. */
    t->cycles = (uint32_t)cnt * TICK_CYCLES;
    t->ccr = cnt;
    t->flag = 1;
}

static int g_fail;

static void expect(const char *name, int cond)
{
    printf("  %-52s %s\n", name, cond ? "PASS" : "FAIL");
    if (!cond)
        g_fail++;
}

static const char *sem_name(Sem s) { return s == SEM_EDGE ? "EDGE" : "LEVEL"; }
static const char *pol_name(Pol p)
{
    return p == POL_STOCK ? "STOCK" : p == POL_TFIX ? "TFIX" : "ELAPSED";
}

static void test_normal(void)
{
    printf("normal 4000 us, work 200 us, across the counter wrap\n");
    for (Sem sem = SEM_EDGE; sem <= SEM_LEVEL; sem++) {
        for (Pol pol = POL_STOCK; pol <= POL_ELAPSED; pol++) {
            Tim t;
            arm_at_match(&t, sem, 65000);
            int ok = 1;
            for (int i = 0; i < 8; i++) {
                Step s = schedule_once(&t, 4000, 200, 0, pol);
                if (s.lost || s.late || s.interval != 8000)
                    ok = 0;
            }
            char buf[80];
            snprintf(buf, sizeof buf, "%s/%s intervals==8000", sem_name(sem), pol_name(pol));
            expect(buf, ok);
        }
    }
}

static void test_exact_equal(void)
{
    printf("callback work equals the returned period (diff == 0 at the sample)\n");
    for (Sem sem = SEM_EDGE; sem <= SEM_LEVEL; sem++) {
        Tim t;
        arm_at_match(&t, sem, 1000);
        Step stock = schedule_once(&t, 1000, 1000, 0, POL_STOCK);
        arm_at_match(&t, sem, 1000);
        Step tfix = schedule_once(&t, 1000, 1000, 0, POL_TFIX);
        arm_at_match(&t, sem, 1000);
        Step el = schedule_once(&t, 1000, 1000, 0, POL_ELAPSED);
        char b[96];
        snprintf(b, sizeof b, "%s STOCK lost=%d diff=%u", sem_name(sem), stock.lost, stock.diff);
        printf("  info %s interval=%u\n", b, stock.interval);
        if (sem == SEM_EDGE) {
            expect("EDGE STOCK loses one revolution", stock.lost && stock.diff == 0 && stock.interval == 1000u * 2u + 65536u);
            expect("EDGE TFIX does not lose it", !tfix.lost && tfix.interval == 2000);
            expect("EDGE ELAPSED does not lose it", !el.lost && el.interval == 2000);
        } else {
            expect("LEVEL STOCK does not lose it (flag reasserts)", !stock.lost && stock.interval == 2000);
            expect("LEVEL TFIX does not lose it", !tfix.lost && tfix.interval == 2000);
        }
    }
}

static void test_window_straddle(void)
{
    printf("match tick falls in the movw between the CCR store and the SR store\n");
    /* period 1000 us = 2000 ticks. Work 999.5 us would be 1999 ticks.
     * Start phase 0. Advance 1999 ticks (phase still 0) then bias so the
     * 2-cycle window crosses the next tick boundary: need phase+2 >= 36,
     * so bias of 35 cycles lands phase at 35, and the 2-cycle window steps
     * one tick. */
    for (Sem sem = SEM_EDGE; sem <= SEM_LEVEL; sem++) {
        Tim t;
        arm_at_match(&t, sem, 0);
        Step stock = schedule_once(&t, 1000, 0, 1999u * TICK_CYCLES + 35, POL_STOCK);
        arm_at_match(&t, sem, 0);
        Step tfix = schedule_once(&t, 1000, 0, 1999u * TICK_CYCLES + 35, POL_TFIX);
        char b[80];
        snprintf(b, sizeof b, "%s STOCK lost=%d diff=%u flag=%d", sem_name(sem), stock.lost, stock.diff, stock.flag_at_decision);
        printf("  info %s\n", b);
        if (sem == SEM_EDGE) {
            expect("EDGE STOCK straddle loses a revolution", stock.lost && stock.diff == 0);
            expect("EDGE TFIX straddle does not", !tfix.lost);
        } else {
            expect("LEVEL STOCK straddle does not (reassert while equal)", !stock.lost);
        }
    }
}

static void test_short_overrun(void)
{
    printf("short period overrun by 50 us takes the immediate path, no extra revolution\n");
    for (Sem sem = SEM_EDGE; sem <= SEM_LEVEL; sem++) {
        for (Pol pol = POL_STOCK; pol <= POL_TFIX; pol++) {
            Tim t;
            arm_at_match(&t, sem, 10);
            Step s = schedule_once(&t, 4000, 4050, 0, pol);
            char b[80];
            snprintf(b, sizeof b, "%s/%s immediate and interval==work", sem_name(sem), pol_name(pol));
            /* work 4050 us = 8100 ticks. Interval should be 8100, not 8100+65536. */
            expect(b, s.late && !s.lost && s.interval == 8100);
        }
    }
}

static void test_long_period(void)
{
    printf("period 20000 us = 40000 ticks (high bit set)\n");
    for (Sem sem = SEM_EDGE; sem <= SEM_LEVEL; sem++) {
        Tim t;
        arm_at_match(&t, sem, 100);
        Step stock = schedule_once(&t, 20000, 500, 0, POL_STOCK);
        arm_at_match(&t, sem, 100);
        Step tfix = schedule_once(&t, 20000, 500, 0, POL_TFIX);
        arm_at_match(&t, sem, 100);
        Step el = schedule_once(&t, 20000, 500, 0, POL_ELAPSED);
        char b[80];
        snprintf(b, sizeof b, "%s STOCK waits the long remainder", sem_name(sem));
        expect(b, !stock.late && !stock.lost && stock.interval == 40000);
        snprintf(b, sizeof b, "%s TFIX also waits (guard unchanged)", sem_name(sem));
        expect(b, !tfix.late && !tfix.lost && tfix.interval == 40000);
        snprintf(b, sizeof b, "%s ELAPSED waits when not overrun", sem_name(sem));
        expect(b, !el.late && !el.lost && el.interval == 40000);

        /* Overrun the 20000 us period by 100 us. */
        arm_at_match(&t, sem, 100);
        stock = schedule_once(&t, 20000, 20100, 0, POL_STOCK);
        arm_at_match(&t, sem, 100);
        tfix = schedule_once(&t, 20000, 20100, 0, POL_TFIX);
        arm_at_match(&t, sem, 100);
        el = schedule_once(&t, 20000, 20100, 0, POL_ELAPSED);
        printf("  info %s long-overrun STOCK lost=%d interval=%u diff=%u late=%d\n",
               sem_name(sem), stock.lost, stock.interval, stock.diff, stock.late);
        expect("STOCK long overrun loses a revolution (both semantics)", stock.lost && !stock.late);
        snprintf(b, sizeof b, "%s TFIX long overrun still loses", sem_name(sem));
        expect(b, tfix.lost && !tfix.late);
        snprintf(b, sizeof b, "%s ELAPSED long overrun does not", sem_name(sem));
        /* work 20100 us = 40200 ticks, immediate, no added revolution */
        expect(b, el.late && !el.lost && el.interval == 40200);
    }
}

static void test_shift_overflow(void)
{
    printf("uint16 microsecond return, shifted into timer ticks\n");
    expect("4000 us -> 8000 ticks", ticks_from_us(4000) == 8000);
    expect("16384 us -> 32768 ticks (late detect disables)", ticks_from_us(16384) == 32768);
    expect("20000 us -> 40000 ticks", ticks_from_us(20000) == 40000);
    expect("32767 us -> 65534 ticks", ticks_from_us(32767) == 65534);
    expect("32768 us -> 0 ticks (shift overflow)", ticks_from_us(32768) == 0);
    expect("53460 us (FrSkyV bind) -> 41384 ticks", ticks_from_us(53460) == 41384);
    expect("65535 us (IKEA) -> 65534 ticks", ticks_from_us(65535) == 65534);
    /* 41384 ticks / 2 = 20692 us, not 53460. */
    expect("FrSkyV scheduled interval is 20692 us", ticks_from_us(53460) / 2 == 20692);
}

static void test_guard_purpose(void)
{
    printf("without the 0x8000 guard a 20000 us period would look already due\n");
    uint16_t period = ticks_from_us(20000);          /* 40000 */
    uint16_t diff = (uint16_t)(40000 - 1000);        /* 39000, high bit set, still in the future */
    int stock_late = (diff & 0x8000) && !(period & 0x8000);
    int naive_late = (diff & 0x8000) != 0;
    expect("stock guard does not call a future 19.5 ms wait late", !stock_late);
    expect("naive signed test would", naive_late);
}

int main(void)
{
    printf("upstream scheduler host model\n");
    test_shift_overflow();
    test_guard_purpose();
    test_normal();
    test_exact_equal();
    test_window_straddle();
    test_short_overrun();
    test_long_period();
    printf("failures %d\n", g_fail);
    return g_fail ? 1 : 0;
}
