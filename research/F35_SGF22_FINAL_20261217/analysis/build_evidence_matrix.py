#!/usr/bin/env python3
"""Build the consolidated F35/SGF22 evidence matrix (CSV + Markdown).

Identity arithmetic (sums, rows, selector, predicted traversal, CRC) is COMPUTED here from the bytes.
Observations (observed row, preferred traversal, counts, statistics) are TRANSCRIBED from the preserved
records named in each row's `record_refs`; for the HOPDIAG 3.4.1 row tests the counts are the ones
rebuilt from the raw logs by reaudit_rows.py (audit/outputs/*_sessions.csv), not the host summaries.

Usage: build_evidence_matrix.py OUT_PREFIX   (writes OUT_PREFIX.csv and OUT_PREFIX.md)
"""
import csv, sys

HOP = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]  # SGF22 table order (nRF channel; MHz = 2400 + ch)
ORDER = [[0, 2, 1, 3], [0, 3, 2, 1], [0, 1, 2, 3], [0, 3, 1, 2]]                                    # indices into NUMERICALLY SORTED channels
SEL_NAME = {0: '1-3-2-4 (table order)', 1: '1-4-3-2 (descending)', 2: '1-2-3-4 (ascending)', 3: '1-4-2-3 (table reversed)'}

def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c

def predicted(id0, id1, id2):
    s = (id0 + id1 + id2) & 0xFF
    row, sel = s % 5, s & 3
    srt = sorted(HOP[row])
    return row, sel, [srt[i] for i in ORDER[sel]]

R2 = 'hopdiag341/host_r2/lab/bench-1217-v341/raw_20261217_160400.log'
R3 = 'hopdiag341/host_r3/lab/bench-1217-v341/raw_20261217_165010.log'
V33 = 'hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log'
V34 = 'hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log'

# (entry, experiment, id bytes, kind, observed_row, row_evidence, preferred_traversal, traversal_status, telemetry, trials, stats,
#  prereg, raw_log, records, quality, limitations, status, independent_identity)
E = [
 ('S1', 'Stock TX1 capture (XN297Dump AUTO, Oct 2)', (0x08, 0x00, 0x92), 'stock-capture', '4', 'direct (stock TX transmits row 4)',
  '24-39-55-71', 'direct chronological stock observation', 'n/a', 'phase-3 timing, 12 samples per channel', 'only 1234 passes ordinal + slot tests (Grok census)',
  'none (historical capture)', 'cross_family: Grok 1231_36495742_TX1_080092 (sha256 ad513d4f...)', 'Grok CONSOLIDATED_EVIDENCE_MATRIX.csv row 1',
  'high', 'factory TX traversal for this identity only', 'retrospective (capture predates the mapping; mapping consistent with it, not tested by it)', 'yes'),
 ('S2', 'Stock TX2 capture (XN297Dump AUTO, Dec 16)', (0x08, 0x00, 0xB1), 'stock-capture', '0', 'direct (stock TX transmits row 0)',
  '12-57-42-27', 'direct chronological stock observation', 'n/a', 'phase-3 timing, 12 samples per channel', 'only 1432 passes ordinal + slot tests (Grok census)',
  'none (historical capture)', 'cross_family: Grok 1231_36495741_TX2_0800B1 (sha256 4f911532...)', 'Grok CONSOLIDATED_EVIDENCE_MATRIX.csv row 2',
  'high', 'factory TX traversal for this identity only', 'retrospective', 'yes'),
 ('R1', 'Retain-one, 3 orders (3.3)', (0x08, 0x00, 0xB1), 'receiver-recovery', '0', 'consistent, not discriminating (id1 = 00, no overflow: all row rules give 0)',
  '12-57-42-27', 'preferred; declared confirmation passed', 'telemetry on transmitted row 0 (see record)', '77 cut trials / 21 rounds (all); declared confirmation 42 / 12',
  'best of 6 tau_w +0.500, corrected p 0.0005; declared FROZEN 12-57-42-27 p 0.0003', 'B1_confirm_20261217.json; PARITY_4ID_20261217.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt; records/results_B1/', 'high', 'id1 not logged by 3.3 B records; 00 per 3.3 identity table (source)', 'exploratory -> declared confirmation', 'yes'),
 ('R2', 'Retain-one, 3 orders (3.3)', (0x08, 0x00, 0x92), 'receiver-recovery', '4', 'consistent, not discriminating',
  '24-39-55-71', 'preferred', 'telemetry on row 4', '47 cut trials / 12 rounds', 'best of 6 tau_w +0.594, corrected p 0.0005', 'PARITY_4ID_20261217.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt; records/results_92/', 'high', 'id1 not logged (00 per source)', 'exploratory (mapping derived post hoc from these data)', 'no (same identity as S1)'),
 ('R3', 'Retain-one, 3 orders (3.3)', (0x08, 0x00, 0x97), 'receiver-recovery', '4', 'consistent, not discriminating',
  '24-71-39-55', 'preferred; declared confirmation passed', 'telemetry on row 4', '97 cut trials / 27 rounds; declared confirmation 31 / 9',
  'best of 6 tau_w +0.477, corrected p 0.0005; declared FROZEN 24-71-39-55 p 0.0007', 'PARITY_4ID_20261217.json; CAMPAIGN_20261217_1320.json', V33,
  'records/results_97/; records/results_97_confirm/', 'high', 'parity rule declared for 97 was UNRESOLVED (retired)', 'exploratory -> declared confirmation', 'yes'),
 ('R4', 'Retain-one, 3 orders (3.3)', (0x08, 0x00, 0x8E), 'receiver-recovery', '0', 'consistent, not discriminating',
  '12-27-42-57', 'preferred', 'telemetry on row 0', '41 cut trials / 12 rounds', 'best of 6 tau_w +0.549, corrected p 0.0005', 'PARITY_4ID_20261217.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt', 'high', '', 'exploratory', 'yes'),
 ('R5', 'Rows 1-3 screening, TABLE x 5 rounds (3.3)', (0x08, 0x00, 0x94), 'receiver-recovery', '1', 'consistent, not discriminating',
  '15-45-30-61', 'preferred (screening)', 'telemetry on row 1', '19 cut trials / 5 rounds', 'corrected p 0.005', 'CAMPAIGN_AMENDMENT_2_20261217_1340.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt', 'moderate', 'screening only; 2-3 transitions unobserved', 'exploratory', 'yes'),
 ('R6', 'Rows 1-3 screening (3.3) + EXP3 targeted (3.4)', (0x08, 0x00, 0x8F), 'receiver-recovery', '1', 'consistent, not discriminating',
  'tie 15-30-45-61 / 15-61-30-45 (screen); rule closer 10/10 on 61->15 (EXP3)', 'PARTIAL: only transition 61->15 tested', 'telemetry on row 1',
  '17 cut trials / 5 rounds; EXP3 10 targeted cuts', 'screen corrected p 0.56; EXP3 sign test p 0.0018 (61->15 only), mean error 1.9 tours',
  'HOPDIAG34_EXP3_20261217_1450.json', V33 + '; ' + V34, 'records/results_exp4/EVIDENCE_MATRIX_20261217_v34_r2.md row 13', 'low-moderate',
  'reverse direction untested; not counted as resolved', 'exploratory + declared targeted test', 'yes'),
 ('R7', 'Rows 1-3 screening (3.3)', (0x08, 0x00, 0x95), 'receiver-recovery', '2', 'consistent, not discriminating',
  '18-65-49-33', 'preferred (screening)', 'telemetry on row 2', '18 cut trials / 5 rounds', 'corrected p 0.010', 'CAMPAIGN_AMENDMENT_2_20261217_1340.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt', 'moderate', 'screening only', 'exploratory', 'yes'),
 ('R8', 'Rows 1-3 screening (3.3)', (0x08, 0x00, 0x90), 'receiver-recovery', '2', 'consistent, not discriminating',
  '18-49-33-65', 'preferred (screening)', 'telemetry on row 2', '17 cut trials / 5 rounds', 'corrected p 0.020', 'CAMPAIGN_AMENDMENT_2_20261217_1340.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt', 'moderate', 'screening only', 'exploratory', 'yes'),
 ('R9', 'Rows 1-3 screening (3.3)', (0x08, 0x00, 0x96), 'receiver-recovery', '3', 'consistent, not discriminating',
  '21-36-52-68', 'preferred (screening)', 'telemetry on row 3', '15 cut trials / 5 rounds', 'corrected p 0.023', 'CAMPAIGN_AMENDMENT_2_20261217_1340.json', V33,
  'records/results_campaign/ALL_cycles_matrices_scores.txt', 'moderate', 'screening only', 'exploratory', 'yes'),
 ('R10', 'Rows 1-3 screening (3.3) + EXP3 targeted (3.4)', (0x08, 0x00, 0x91), 'receiver-recovery', '3', 'consistent, not discriminating',
  'best 21-68-52-36 (not significant)', 'UNRESOLVED', 'telemetry on row 3', '18 cut trials / 5 rounds; EXP3 targeted', 'screen corrected p 0.36; EXP3 rule 5 / alt 2 / ties 3, p 0.28',
  'HOPDIAG34_EXP3_20261217_1450.json', V33 + '; ' + V34, 'records/results_exp4/EVIDENCE_MATRIX_20261217_v34_r2.md row 13', 'low', 'not separated from alternatives', 'exploratory + declared targeted test', 'yes'),
 ('R11', 'OWN declared selector test (3.3)', (0x2F, 0x00, 0x3D), 'receiver-recovery', '3', 'consistent, not discriminating',
  '21-52-36-68', 'preferred (declared)', 'telemetry on row 3', '41 cut trials / 12 rounds', 'best tau_w +0.558, corrected p 0.0003; id2 cycle p 0.99; xor cycle below',
  'SELECTORS_OWN_93_20261217_1405.json', V33, 'records/results_campaign/ALL_cycles_matrices_scores.txt', 'high', 'id1 = 00: does not test id1', 'prospective (declared)', 'yes'),
 ('R12', '93 declared prospective validation (3.3)', (0x08, 0x00, 0x93), 'receiver-recovery', '0', 'consistent, not discriminating',
  '12-57-27-42', 'preferred (declared prediction)', 'telemetry on row 0', '31 cut trials / 9 rounds; 10/12 transitions, 0 mismatches', 'tau_w +0.575, corrected p 0.0003',
  'SELECTORS_OWN_93_20261217_1405.json', V33, 'records/results_campaign/ALL_cycles_matrices_scores.txt', 'high', 'all candidate selectors predicted the same cycle', 'prospective (declared)', 'yes'),
 ('R13', 'EXP1 selector discrimination (3.4, declared primary)', (0x09, 0x00, 0x91), 'receiver-recovery', '4', 'consistent, not discriminating',
  '24-39-55-71', 'preferred (declared)', 'telemetry on row 4', '3 orders x 20 trials, 12 rounds', 'sum beats XOR 10:1 (Holm p 0.007) and id2 10:1 (Holm p 0.008); best of 6 corrected p 0.0007',
  'HOPDIAG34_EXP1_EXP2_20261217_1440.json', V34, 'records/results_exp4/EVIDENCE_MATRIX_20261217_v34_r2.md row 11', 'high',
  '3 of 12 transitions mismatch (all onto 24, +1 tour)', 'prospective (declared)', 'yes'),
 ('R14', 'EXP2 id1 in selector (3.4, declared)', (0x08, 0x05, 0x92), 'receiver-recovery', '4', 'consistent, not discriminating (two-byte and three-byte rows both 4)',
  '24-71-39-55', 'preferred over ascending (declared comparison)', 'telemetry on row 4', '3 orders x 15 trials', 'id1-included cycle beats ascending 9:0 rounds, p 0.004',
  'HOPDIAG34_EXP1_EXP2_20261217_1440.json', V34, 'records/results_exp4/EVIDENCE_MATRIX_20261217_v34_r2.md row 11', 'high', 'does not test id1 in the row', 'prospective (declared)', 'yes'),
 ('B', 'Row test 08 02 92 (3.4.1 bindrows; 3 runs)', (0x08, 0x02, 0x92), 'direct-row-test', '1',
  'direct: run1 NEITHER (rows 4,1,4,1 all 0); run2 rows 1,4,1,4 -> ONLY row 1 (row1 327/511, 319/540 pre/post; row4 0); run3 rows 4,1,4,1 -> ONLY row 1 (row1 316/530, 305/527; row4 0)',
  'n/a (selector 0 not tested)', 'not tested', 'see row evidence; all replies on row-1 channels (45, 61, 15), 0 off-row', '3 runs x 8 sessions, all 24 valid; bind ACK 7 / 49 / 37 cycles',
  'outcome rule (declared): one row >= 30 replies in every valid block, other < 5',
  'HOPDIAG341_B_middle_byte_row_20261217_1605.json; AMENDMENT_2; B_NOTE_run1_run2 (16:21); B_RUN3_DECLARATION (16:26)', R2,
  'records/hdbridge/results/r33_B_080292_r2.json, r33_B_080292_r2rev.json, r33c_B_080292_run3.json; audit/outputs/R2_sessions.csv sessions 13-36',
  'moderate', 'Under AMENDMENT_2 a NEITHER followed by ONLY_row is ACQUISITION_DEPENDENT (no arithmetic conclusion). Run 3 was added after runs 1-2 (declared before its data) and attributes run 1 to operator timing; the cause of run 1 remains uncertain. Row 1 support from B is therefore conditional.',
  'prospective (declared); run 3 added after runs 1-2', 'yes'),
 ('C1', 'Row test 08 01 92 (3.4.1; RX03 identity)', (0x08, 0x01, 0x92), 'direct-row-test', '0',
  'direct: rows 4,0,4,0 -> ONLY row 0 (row0 321/527 on ch27, 317/544 on ch57; row4 0/0, 0/0)', 'n/a (selector 3 not tested)', 'not tested',
  'all replies on row-0 channels, 0 off-row', '8 sessions, all valid; bind ACK 11 cycles', 'declared outcome rule', 'HOPDIAG341_C_08_01_92_20261217_1605.json', R2,
  'records/hdbridge/results/r34_C1_080192_r2.json; audit/outputs/R2_sessions.csv sessions 37-44', 'high', 'one run (no repeat triggered)', 'prospective (declared)', 'yes'),
 ('C2', 'Row test 08 01 91 + selector check (3.4.1)', (0x08, 0x01, 0x91), 'direct-row-test', '4',
  'direct: rows 3,4,3,4 -> ONLY row 4 (row4 300/476, 326/537; row3 0/0, 0/0)', 'best 24-39-55-71 (not significant); asc vs desc 1:0, 2 ties', 'INCONCLUSIVE (selector)',
  'all replies on row-4 channels, 0 off-row', 'row: 8 sessions valid, bind ACK 61 cycles (after an aborted attempt, ACK 6805 and 205); selector: 10 cut trials / 3 rounds',
  'selector best of 6 corrected p 0.808 (20,000 permutations, seed 99; reproduced exactly); declared descending cycle p 0.916; asc vs desc sign-flip p 1', 'HOPDIAG341_C2_08_01_91_20261217_1605.json; C2_CLARIFICATION (16:40)', R2,
  'records/hdbridge/results/r35b_C2_080191_retry.json, r35c_C2_selector.json; records/results_341/C2_selector_*; audit/outputs/R2_sessions.csv sessions 45-53',
  'row high; selector low', 'selector test underpowered (3 rounds); session 53 trials all on row 4 (ROW A after DONE, not counted)', 'prospective (declared)', 'yes'),
 ('D', 'Row test 88 00 92: 8-bit overflow (3.4.1)', (0x88, 0x00, 0x92), 'direct-row-test', '1',
  'direct: rows 1,2,1,2 -> ONLY row 1 (row1 311/526, 332/545; row2 0/0, 0/0)', 'n/a (selector 2 under both)', 'not tested', 'all replies on row-1 channels, 0 off-row',
  '8 sessions, all valid; bind ACK 37 cycles', 'declared outcome rule', 'HOPDIAG341_D_overflow_20261217_1605.json', R2,
  'records/hdbridge/results/r36_D_880092_r2.json; audit/outputs/R2_sessions.csv sessions 54-61', 'high', 'id1 = 00: tests wrap, not the middle byte', 'prospective (declared)', 'yes'),
 ('F', 'Three-hypothesis discriminator 08 02 F7 (3.4.1)', (0x08, 0x02, 0xF7), 'direct-row-test', '1',
  'direct: rows 0,2,1,0,2,1 -> ONLY_ROW_1 (row1 315/527, 311/535 raw; row0, row2 0 in all 8 sessions)', 'n/a (selector 1 not tested)', 'not tested',
  'all replies on ch30, 0 off-row', '12 sessions, all valid; bind ACK 55 then 37 cycles (after power cycle)', 'declared outcome rule',
  'HOPDIAG341_F_080207F7_20261217_1650.json', R3, 'records/hdbridge/results/r37_F_0802F7.json; audit/outputs/F_sessions.csv', 'high', 'one run (no repeat triggered)', 'prospective (declared)', 'yes'),
 ('H', 'Historical RX03 bind failure (f192b162, Dec 9)', (0x08, 0x01, 0x92), 'historical', 'row 4 transmitted', 'source reading: SGF22_set_hops(08,92) -> row 4; operator-observed bind FAIL',
  'n/a', 'n/a', 'none recorded', 'operator observation only', 'none', 'none', 'none (no raw log of the failure)', 'proposal/capture-analysis:docs/SAYZON_F35_RX03.md (DIY fork, f192b162)',
  'low (operator observation)', 'cause INFERRED from C1 (row 4 silent, row 0 responds with identical address/bind construction); the historical binary was not re-run', 'retrospective', 'no (same identity as C1)'),
 ('E1', 'Wake fix smoke (3.4.1)', (0x08, 0x00, 0x92), 'timing', '4', 'n/a', 'n/a', 'n/a', 'n/a', '6/6 trials valid; 3 frozen 40 ms gaps', 'first post-gap TX complete in 520 us; resume deviation -1..+2 us',
  'HOPDIAG341_E1_wake_smoke_20261217_1605.json', R2, 'records/results_341/E1_interruptions.csv; audit/outputs/gapscan_all.csv', 'high', 'smoke test only', 'prospective (declared)', 'no'),
 ('E2', 'Blackout timing (3.4.1)', (0x08, 0x00, 0x92), 'timing', '4', 'n/a', 'n/a', 'n/a', 'n/a', '27 valid (18 frozen, 9 advancing), 0 excluded',
  'E2a duration vs steps tau 0.569, p 0.00025 (Holm 0.0005); E2b frozen vs advancing T 0.333, p 1 (no detectable difference; NOT equivalence)',
  'HOPDIAG341_E2_timing_20261217_1605.json', R2, 'records/results_341/E2_*; audit/outputs/E2_rerun.txt', 'moderate', 'steps 24-32 ms 1; 48 1-2; 64-80 2; 95 2-3; small n per condition', 'prospective (declared)', 'no'),
 ('X4', 'EXP4 frozen-gap timing (3.4) - INVALID', (0x08, 0x00, 0x92), 'timing', '4', 'n/a', 'n/a', 'n/a', 'n/a', '72/72 frozen trials invalid (TX-complete timeout on first post-gap packet)',
  'declared test C1 not evaluated', 'HOPDIAG34_EXP4_20261217_1500.json; AMENDMENT; CORRIGENDUM (08 00 92, not 08 05 92)', V34, 'records/results_exp4/EXP4_FROZEN_GAP_AUDIT_AND_TIMING_20261217.md; audit/outputs/gapscan_v34.csv',
  'invalid', 'radio power-down during gap; replaced by E1/E2', 'declared, invalidated by defect', 'no'),
 ('X3', '64 ms blackouts on 97 (3.3) - WITHDRAWN', (0x08, 0x00, 0x97), 'timing', '4', 'n/a', 'n/a', 'n/a', 'n/a', '15/15 with uncounted TX-complete timeout',
  'interpretation "one step per tour" withdrawn', 'none (exploratory)', V33, 'records/results_exp4/EVIDENCE_MATRIX_20261217_v34_r2.md row 8a', 'invalid', 'timing-contaminated', 'exploratory, withdrawn', 'no'),
]

def main(prefix):
    cols = ['entry', 'experiment', 'identity', 'id0', 'id1', 'id2', 'flight_address_crc8', 'sum_full_width', 'sum_8bit',
            'row_predicted_sum8', 'row_alt_two_byte_8bit (id0+id2)', 'row_alt_full_width (sum%5)', 'row_observed', 'evidence_kind', 'row_evidence',
            'tx_channels_table_order', 'tx_channels_sorted', 'tx_MHz_sorted', 'selector_sum8&3', 'selector_alt_two_byte (id0+id2)&3', 'traversal_predicted',
            'traversal_preferred_or_observed', 'traversal_status', 'telemetry_counts', 'trials_valid_invalid', 'statistics', 'preregistration', 'raw_log',
            'record_refs', 'quality', 'limitations', 'exploratory_or_prospective', 'independent_identity']
    rows = []
    for (ent, exp, (a, b, c), kind, obs, rowev, pref, tstat, tele, trials, stats, prereg, raw, rec, q, lim, status, indep) in E:
        row, sel, trav = predicted(a, b, c)
        s2 = (a + c) & 0xFF
        rows.append(dict(zip(cols, [ent, exp, '%02X %02X %02X' % (a, b, c), '%02X' % a, '%02X' % b, '%02X' % c, '%02X' % crc8([0x55, a, b, c]),
            a + b + c, (a + b + c) & 0xFF, row, s2 % 5, (a + b + c) % 5, obs, kind, rowev, '/'.join(map(str, HOP[row])),
            '/'.join(map(str, sorted(HOP[row]))), '/'.join(str(2400 + x) for x in sorted(HOP[row])), '%d %s' % (sel, SEL_NAME[sel]), s2 & 3,
            '-'.join(map(str, trav)), pref, tstat, tele, trials, stats, prereg, raw, rec, q, lim, status, indep])))
    with open(prefix + '.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    # Markdown: compact main table + per-entry details
    with open(prefix + '.md', 'w') as f:
        f.write('# F35 / SGF22 consolidated evidence matrix (2026-12-17)\n\n')
        f.write('Generated by `analysis/build_evidence_matrix.py`. Arithmetic columns are computed from the identity bytes; observations are transcribed from the records listed per entry. '
                'Counts for the 3.4.1 row tests are the ones rebuilt from raw logs (`audit/outputs/*_sessions.csv`). Full columns are in the CSV.\n\n')
        f.write('Rows are indices into the SGF22 hop table. Traversals are written as channel numbers (MHz = 2400 + channel). '
                '"independent_identity = no" marks repeats or other records of an identity already counted.\n\n')
        f.write('| Entry | Identity | Sum (full / 8-bit) | Row: sum8 / (id0+id2) / full | Observed row | Evidence kind | Predicted traversal | Preferred / observed | Traversal status | Status | Independent |\n')
        f.write('|---|---|---|---|---|---|---|---|---|---|---|\n')
        for r in rows:
            f.write('| %s | %s | %s / %s | %s / %s / %s | %s | %s | %s | %s | %s | %s | %s |\n' % (r['entry'], r['identity'], r['sum_full_width'], r['sum_8bit'],
                r['row_predicted_sum8'], r['row_alt_two_byte_8bit (id0+id2)'], r['row_alt_full_width (sum%5)'], r['row_observed'], r['evidence_kind'],
                r['traversal_predicted'], r['traversal_preferred_or_observed'], r['traversal_status'], r['exploratory_or_prospective'], r['independent_identity']))
        f.write('\n## Entry details\n\n')
        for r in rows:
            f.write('### %s: %s (%s)\n\n' % (r['entry'], r['experiment'], r['identity']))
            for k in ('flight_address_crc8', 'tx_channels_table_order', 'tx_MHz_sorted', 'selector_sum8&3', 'row_evidence', 'telemetry_counts', 'trials_valid_invalid',
                      'statistics', 'preregistration', 'raw_log', 'record_refs', 'quality', 'limitations'):
                f.write('- **%s**: %s\n' % (k, r[k]))
            f.write('\n')
    print('wrote', prefix + '.csv', prefix + '.md', len(rows), 'entries')

if __name__ == '__main__':
    main(sys.argv[1])
