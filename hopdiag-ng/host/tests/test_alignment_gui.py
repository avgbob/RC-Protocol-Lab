"""Browser test of the alignment display in app/ui.html (alignView / alignTimelines), with real engine results.

Renders every status in headless Chrome (HDNG_CHROMIUM or google-chrome/chromium on PATH) and checks what the operator
sees: the status is never shown as validated unless it is `valid`; drift and validity come from the result object;
ambiguous/insufficient/invalid/stale results keep the two receiver timelines separate; a conditional result is drawn
mapped only inside its validity intervals and states that it does not authorise retuning. Skips (exit 0 with a
message) only when no Chromium-family browser is available."""
import json, random, re, shutil, sys, unittest
from pathlib import Path
HOST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOST / 'capture_ng'))
import dual_alignment as DA                   # noqa: E402
from frames import decode_line                # noqa: E402
from alignment import freshness               # noqa: E402

UI = (HOST.parent / 'app/ui.html').read_text()


def js_block():
    start = UI.index('/* ---------------------------------------------------------------- two-receiver alignment')
    end = UI.index('async function experimentView(id){')
    esc = re.search(r'const esc=.*?;\n', UI).group(0)
    raw = re.search(r'const raw=.*?;\n', UI).group(0)
    return esc + raw + UI[start:end]


def samples():
    recs = [decode_line(l) for l in (HOST.parent / 'tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines')
            .read_text().splitlines() if l.startswith('@raw')]
    a1 = [i for i, r in enumerate(recs) if r['class'] == 'bind_a1'][0]
    rng = random.Random(3)
    def rx(truth):
        return [{**r, 't_us': r['t_us'] + truth} for i, r in enumerate(recs) if i in (a1 - 1, a1) or rng.random() > .29]
    cond = DA.compute(rx(0), rx(250_000))
    assert cond['status'] == 'conditional', cond['reason']
    a0 = [r for r in recs if r['class'] == 'bind_a0']
    amb = DA.compute(a0, a0)
    inv = {**cond, 'status': 'invalid', 'reason': 'observations contradict the declared bounds'}
    stale = freshness(cond, cond['validity_interval_us'][1] + 10**8, DA.FRESH_US)
    ins = DA.compute([], [])
    return {'conditional': cond, 'ambiguous': amb, 'invalid': inv, 'stale': stale, 'insufficient_evidence': ins}


def browser():
    import os
    for name in (os.environ.get('HDNG_CHROMIUM'), 'google-chrome', 'chromium', 'chromium-browser', 'google-chrome-stable'):
        if name and (shutil.which(name) or Path(name).exists()):
            return shutil.which(name) or name
    return None


class AlignmentGui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        exe = browser()
        if not exe:
            raise unittest.SkipTest('no Chromium-family browser found (set HDNG_CHROMIUM)')
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.b = cls.pw.chromium.launch(executable_path=exe, args=['--no-sandbox'])
        cls.page = cls.b.new_page()
        cls.page.set_content('<main id="m"></main>')
        cls.page.add_script_tag(content=js_block() + '\nwindow.alignView=alignView;')
        cls.S = json.loads(json.dumps(samples()))

    @classmethod
    def tearDownClass(cls):
        cls.b.close(); cls.pw.stop()

    def render(self, al):
        self.page.evaluate('al => { document.getElementById("m").innerHTML = alignView(al); }', al)
        return self.page.inner_text('#m'), self.page.inner_html('#m')

    def field(self, name):
        return self.page.eval_on_selector(f'[data-align-{name}]', 'e => e.textContent')

    def test_conditional_is_not_presented_as_valid(self):
        text, html = self.render(self.S['conditional'])
        self.assertIn('data-align-status="conditional"', html)
        self.assertIn('conditional (depends on unvalidated assumptions)', text)
        self.assertTrue(self.field('retune').startswith('not authorised'))
        self.assertIn('never retunes', self.field('retune'))
        self.assertIn('Hardware-validated: no', text)
        self.assertIn('data-align-timelines="mapped"', html)
        self.assertIn('Conditional on unvalidated inputs', self.field('conditions'))
        self.assertIn('timestamp_error_us = 100', self.field('conditions'))
        self.assertNotIn('b-ok', html)

    def test_drift_and_validity_come_from_the_result(self):
        al = self.S['conditional']
        self.render(al)
        if al['drift']['status'] == 'bounded':
            self.assertIn('interval, no point estimate', self.field('drift'))
        else:
            self.assertIn(al['drift']['reason'], self.field('drift'))
        self.assertIn('no extrapolation', self.field('validity'))
        mod = {**al, 'drift': {'status': 'unavailable', 'reason': 'one re-anchoring segment: drift is not observable'}}
        self.render(mod)
        self.assertIn('drift is not observable', self.field('drift'))

    def test_non_accepted_statuses_keep_timelines_separate(self):
        for st in ('ambiguous', 'invalid', 'stale', 'insufficient_evidence'):
            text, html = self.render(self.S[st])
            self.assertIn(f'data-align-status="{st}"', html, st)
            self.assertTrue(self.field('retune').startswith('not authorised'), st)
            self.assertNotIn('data-align-timelines="mapped"', html, st)
            self.assertNotIn('b-ok', html)
            self.assertEqual(self.field('offset'), 'unavailable', st)

    def test_ambiguous_shows_no_offset_and_explains(self):
        text, html = self.render(self.S['ambiguous'])
        self.assertIn('data-align-timelines="separate"', html)
        self.assertIn('not mapped onto receiver 1', text)
        self.assertIn('not established', self.field('identity'))

    def test_monitor_failure_is_visible(self):
        start = UI.index('${v.retune?`<p><b>Second receiver:</b>')
        snippet = UI[start:UI.index('\n', start)]
        self.assertIn('data-monitor-error', snippet)
        self.assertIn('Receiver 2 was not retuned', snippet)


if __name__ == '__main__':
    unittest.main()
