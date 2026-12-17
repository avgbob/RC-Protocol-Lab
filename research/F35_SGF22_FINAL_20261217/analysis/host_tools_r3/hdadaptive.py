#!/usr/bin/env python3
"""Closed-loop investigation on top of hdlab: choose the experiment that best separates the receiver models still
standing, run it as exploration, and only if it separates them, repeat it as a declared confirmatory run with a fresh
session (new seed, new trial order). Models are removed only by confirmatory outcomes.

Guards against searching until something looks significant:
  - every candidate experiment and its predictions are fixed in hdlab.CATALOG before any data;
  - each catalogue entry is run at most once as exploration and once as confirmation (no re-rolling);
  - confirmatory runs are declared in the journal, with the predicted outcome, before they start;
  - the journal counts confirmatory tests; every firmware verdict uses alpha = 0.05, so the report states the
    family-wise bound (count x 0.05) next to the claims;
  - an invalid or inconclusive run removes nothing and is not repeated automatically.
Human steps (activation, power cycles) are asked for and recorded; the loop waits for them.
"""
import hdlab


def investigate(lab, alive=None, max_runs=8, confirm=True, catalog=hdlab.CATALOG):
    alive = list(alive or hdlab.MODELS)
    done, n_conf, log = set(), 0, []
    lab.journal('investigation_start', models=alive, catalog={k: v['predicts'] for k, v in catalog.items()}, max_runs=max_runs)
    runs = 0
    while runs < max_runs and len(alive) > 1:
        pick = hdlab.select_next(alive, done, catalog)
        if not pick:
            lab.journal('stop', reason='no remaining experiment separates the models still standing', alive=alive); break
        name, score, pairs = pick; e = catalog[name]; done.add(name)
        lab.journal('decision', chose=name, separates_pairs=pairs, per_minute=round(score, 3), alive=alive,
                    rationale='most model pairs separated per minute among unused catalogue entries')
        if e.get('needs_activation') is not None:
            if not _ensure_activation(lab, e['needs_activation']):
                lab.journal('skip', run=name, reason='required activation state not reached'); continue
        res = lab.run(name, e['config'], purpose=f'exploration: separate {pairs} model pairs', max_minutes=e['minutes'] * 3,
                      role='exploratory', separates=alive, needs_activation=e.get('needs_activation'))
        runs += 1; out = hdlab.outcome_class(res)
        log.append((name, 'exploratory', out))
        preds = {e['predicts'][m] for m in alive}
        if out is None or out in ('INCONCLUSIVE', 'NONE') or len(preds) < 2:
            lab.journal('note', run=res['run'], outcome=out, action='nothing removed; not repeated'); continue
        if not confirm or runs >= max_runs: continue
        n_conf += 1
        lab.journal('declare_confirmatory', experiment=name, predicted_outcome=out, test_number=n_conf,
                    rule='models whose prediction differs from this outcome are removed if the independent repeat gives it again')
        if e.get('needs_activation') is not None and not _ensure_activation(lab, e['needs_activation']):
            lab.journal('skip', run=name, reason='activation for confirmation not reached'); continue
        res2 = lab.run(name + '-confirm', e['config'], purpose=f'confirmation of {out}', max_minutes=e['minutes'] * 3,
                       role='confirmatory', separates=alive, decision_rule=f'outcome == {out}', needs_activation=e.get('needs_activation'))
        runs += 1; out2 = hdlab.outcome_class(res2); log.append((name, 'confirmatory', out2))
        if out2 == out and not any(e['predicts'][m] == out2 for m in alive):
            lab.journal('unexplained_outcome', experiment=name, outcome=out2, alive=alive,
                        action='no standing model predicts this confirmed outcome: models kept, flagged for a new hypothesis')
            lab.hd.notify(f'{name}: confirmed outcome {out2} is predicted by no standing model - needs a human look')
        elif out2 == out:
            before = alive; alive = hdlab.update_models(alive, e, out2, 'confirmatory')
            lab.journal('models_updated', removed=[m for m in before if m not in alive], alive=alive, confirmatory_tests=n_conf)
        else:
            lab.journal('not_confirmed', exploratory=out, confirmatory=out2, action='nothing removed')
    lab.journal('investigation_end', alive=alive, confirmatory_tests=n_conf,
                familywise_note=f'{n_conf} confirmatory tests at alpha 0.05 each: family-wise error <= {0.05 * n_conf:.2f}')
    return alive, log


def _ensure_activation(lab, want_active):
    st = lab.hd.status()
    if want_active and st.get('act') == 2: return True
    if not want_active and st.get('act') == 1: return True
    if want_active:
        r = lab.hd.init_procedure()
        lab.journal('human_step', step='INIT', result=r)
        return r == 'activated'
    a = lab.hd.ask('This run needs the aircraft NOT activated: power-cycle the aircraft now, wait for the link, then type DONE:')
    lab.journal('human_step', step='power cycle for non-activated state', answer=a)
    if a.strip().upper() != 'DONE': return False
    lab.hd.act(False); return True
