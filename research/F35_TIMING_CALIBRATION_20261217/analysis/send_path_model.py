#!/usr/bin/env python3
"""Compiled-code comparison of the SEND path: production V13, the Dec 14 calibration binary (f35cal 3) and r6.

1. Executes SGF22_callback() of each ELF in a Cortex-M3 emulator (tools/send_path_emu.py) from entry to the end of
   the payload write (the TX launch: CE is held active on the IRX4 Plus), for a first packet (RF_CH written) and a
   second packet, and the first-check callback up to its STATUS read. Counts instructions and SPI bytes.
2. Converts counts to time with two constants fitted to r6's own bench measurement (D3: trigger median 187 us for
   first packets, 179 us for second packets): a = us per executed instruction, s = us per SPI byte (4.5 MHz SPI
   clock plus the RXNE wait loop). Two equations, two unknowns: the fit itself has no residual.
3. Validates the fit on a measurement it was not fitted to: r6 with C=1 (RF_CH rewritten on second packets),
   bench median 187 us.
4. Predicts the deadline-to-launch and deadline-to-check differences between the three builds, adding the measured
   SEND lateness, and compares them with the measured A-B-A completion shift.

  python3 send_path_model.py           (needs: pip install unicorn pyelftools)
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import send_path_emu as E                                        # noqa: E402
import unicorn                                                   # noqa: E402

FW = os.path.join(HERE, '..', 'firmware')
ELFS = {'V11 PR #1231 (7c1116f9)': os.path.join(FW, 'production_reference', 'F35_V11_AETR.elf'),
        'V13 production (6a9cb5a7)': os.path.join(FW, 'production_reference', 'F35_V13_AETR.elf'),
        'Dec 14 f35cal 3 (36d77b8)': os.path.join(FW, 'dec14_f35cal3', 'F35_CAL_CONSOLE_r3_current_driver.elf'),
        'r6 f35cal 4 (e94493f6)': os.path.join(FW, 'f35cal4', 'F35_CAL4_AETR_r6.elf')}
R6 = 'r6 f35cal 4 (e94493f6)'
MEAS = dict(r6_first=187.0, r6_second=179.0, r6_second_C1=187.0)   # D3-c-no-standby medians (analysis/output)
# scheduler lateness (callback entry - deadline), means in us: (SEND, first check). r6: 1 us histogram (floor);
# Dec 14 console: firmware integer means (floor), taken a few instructions after entry. Not measured on production.
LATE = {'V11 PR #1231 (7c1116f9)': None, 'V13 production (6a9cb5a7)': None, 'Dec 14 f35cal 3 (36d77b8)': (1.0, 1.0), R6: (2.03, 2.04)}


def run(elf, pos, state=4, c1=False):
    real = unicorn.Uc.emu_start
    if c1:
        syms = E.load(elf)[0]
        a = [v[0] for k, v in syms.items() if k.endswith('6F35C_p')][0]
        def patched(self, b, u, timeout=0, count=0):
            self.mem_write(a + 21, b'\x01')                   # F35C_par_t.C (offset 21)
            return real(self, b, u, timeout, count)
        unicorn.Uc.emu_start = patched
    try:
        return E.run(elf, True, pos, state)
    finally:
        unicorn.Uc.emu_start = real


def main():
    res = {}
    for name, elf in ELFS.items():
        f = run(elf, 2); s = run(elf, 3); c = run(elf, 3, state=5)
        res[name] = dict(first_instr=f['instr_to_trigger'], first_spi=f['spi_bytes_to_trigger'],
                         second_instr=s['instr_to_trigger'], second_spi=s['spi_bytes_to_trigger'],
                         check_instr=c['instr_to_first_spi_write'], micros_calls_send=f['micros_calls'],
                         pre_first=f['per_function_to_trigger'], pre_second=s['per_function_to_trigger'])
    c1 = run(ELFS[R6], 3, c1=True)
    r = res[R6]
    # fit: first = a*Nf + s*Bf ; second = a*Ns + s*Bs
    def fit(m1, m2):
        Nf, Bf, Ns, Bs = r['first_instr'], r['first_spi'], r['second_instr'], r['second_spi']
        det = Nf * Bs - Ns * Bf
        a = (m1 * Bs - m2 * Bf) / det; s = (Nf * m2 - Ns * m1) / det
        return a, s
    a, s = fit(MEAS['r6_first'], MEAS['r6_second'])
    sens = [fit(MEAS['r6_first'] + d1, MEAS['r6_second'] + d2) for d1 in (-0.5, 0.5) for d2 in (-0.5, 0.5)]
    out = []
    out.append(f'fit on r6 D3 medians: a = {a:.4f} us/instruction ({a * 72:.2f} cycles at 72 MHz), s = {s:.3f} us/SPI byte')
    out.append(f'  median +-0.5 us (1 us histogram bins): a {min(x[0] for x in sens):.4f}..{max(x[0] for x in sens):.4f}, '
               f's {min(x[1] for x in sens):.3f}..{max(x[1] for x in sens):.3f}')
    pc1 = a * c1['instr_to_trigger'] + s * c1['spi_bytes_to_trigger']
    out.append(f'validation, r6 C=1 second packet: {c1["instr_to_trigger"]} instructions, {c1["spi_bytes_to_trigger"]} SPI bytes '
               f'-> predicted {pc1:.1f} us, measured median {MEAS["r6_second_C1"]:.0f} us (p5-p95 185-189)')
    out.append('')
    out.append(f'{"build":28s} {"first: instr/SPI -> us":>26s} {"second: instr/SPI -> us":>27s} {"check instr -> us":>18s}')
    pred = {}
    for name, v in res.items():
        tf = a * v['first_instr'] + s * v['first_spi']; ts = a * v['second_instr'] + s * v['second_spi']; tc = a * v['check_instr']
        pred[name] = (tf, ts, tc)
        out.append(f'{name:28s} {v["first_instr"]:6d}/{v["first_spi"]:2d} -> {tf:6.1f}     {v["second_instr"]:6d}/{v["second_spi"]:2d} -> {ts:6.1f}     '
                   f'{v["check_instr"]:5d} -> {tc:4.1f}')
    out.append('')
    out.append('predicted completion-edge shift relative to r6 (positive = completes earlier in W terms):')
    out.append('  shift = (r6 launch - build launch) - (r6 check - build check) + (SEND lateness difference) - (check lateness difference)')
    for name in res:
        if name == R6:
            continue
        l6 = LATE[R6]; lb = LATE[name]
        # a later SEND entry delays the launch (shift +), a later check entry gives the radio more time (shift -)
        dl = ((l6[0] - lb[0]) - (l6[1] - lb[1])) if lb is not None else None
        for k, lab in ((0, 'first'), (1, 'second')):
            core = (pred[R6][k] - pred[name][k]) - (pred[R6][2] - pred[name][2])
            tot = f'{core + dl:+.1f} us' if dl is not None else f'{core:+.1f} us + lateness difference (not measured on production)'
            out.append(f'  {name:28s} {lab:6s}: launch/check {core:+.1f} us, lateness {f"{dl:+.1f}" if dl is not None else "?"} -> {tot}')
    # physically constrained variant: the SPI byte cannot be shorter than 8 bits at 4.5 MHz (1.78 us); allow up to
    # 2.2 us for the RXNE loop. a then follows from the second-packet median alone.
    out.append('')
    out.append('constrained variant: s fixed to 1.78..2.20 us/SPI byte (4.5 MHz clock + loop), a from the r6 second-packet median:')
    for sv in (1.78, 2.20):
        av = (MEAS['r6_second'] - sv * r['second_spi']) / r['second_instr']
        f6 = av * r['first_instr'] + sv * r['first_spi']
        line = f'  s {sv:.2f} -> a {av:.4f}; r6 first predicted {f6:.1f} (measured 187), C=1 {av * c1["instr_to_trigger"] + sv * c1["spi_bytes_to_trigger"]:.1f} (187)'
        for name in res:
            if name == R6:
                continue
            v = res[name]
            d1 = av * (r['first_instr'] - v['first_instr']) - av * (r['check_instr'] - v['check_instr'])
            d2 = av * (r['second_instr'] - v['second_instr']) - av * (r['check_instr'] - v['check_instr'])
            lb = LATE[name]
            line += f'; vs {name.split(" (")[0]}: first {d1:+.1f}, second {d2:+.1f} us'
        out.append(line)
    out.append('')
    out.append('measured r6 - Dec 14 shift (A-B-A, per-class reconstruction): second packets 50 % point r6 497 vs B < 490 '
               '(66 % at 490, 100 % at 495) -> about 7-8 us; first packets r6 505 vs B between 495 (0 %) and 500 (99 %) -> 5-10 us.')
    out.append('')
    out.append('instructions executed before the launch, per function, where the builds differ (first packet / second packet):')
    try:
        import cxxfilt
        dm = cxxfilt.demangle
    except Exception:
        dm = lambda x: x
    names = sorted(set().union(*[set(v['pre_first']) | set(v['pre_second']) for v in res.values()]))
    keys = list(res)
    out.append('  ' + '  '.join(f'{k.split(" (")[0][:14]:>16s}' for k in keys) + '  function')
    for n in names:
        vals = [(res[k]['pre_first'].get(n, 0), res[k]['pre_second'].get(n, 0)) for k in keys]
        if len(set(vals)) > 1:
            try:
                nm = dm(n)
            except Exception:
                nm = n
            out.append('  ' + '  '.join(f'{a:7d} /{b:6d}' for a, b in vals) + f'  {nm[:80]}')
    txt = '\n'.join(out)
    print(txt)
    os.makedirs(os.path.join(HERE, 'output'), exist_ok=True)
    open(os.path.join(HERE, 'output', 'send_path_model.txt'), 'w').write(txt + '\n')
    json.dump(dict(fit=dict(a_us_per_instr=a, s_us_per_spi_byte=s, sensitivity=sens), builds=res,
                   validation_c1=dict(instr=c1['instr_to_trigger'], spi=c1['spi_bytes_to_trigger'], predicted_us=pc1,
                                      measured_us=MEAS['r6_second_C1'])),
              open(os.path.join(HERE, 'output', 'send_path_model.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
