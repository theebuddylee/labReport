import unittest

from lab_estradiol_scoring import assess_result, prepare_api_import, score_lab_results
from lab_reference import assess_result as lab_assess
from lab_chart_presentation import chart_presentation
from test_reviewed_markers import CATALOG, app, row


def ingest(group, *rows):
    return prepare_api_import(dict(collection='2026-12-07', rows=list(rows)),
                              app['manual_map'], CATALOG[group], group)


class EstradiolScoringTests(unittest.TestCase):
    def test_only_missing_women_estradiol_uses_catalog_scoring(self):
        for value, expected in ((33, 0), (45, .75), (55, 1)):
            for reference in (None, {}):
                v, _, c = ingest('Women', row('Estradiol', value, 'pg/mL', reference_range=reference))
                m = c['Estradiol']
                a = assess_result(v['Estradiol'], m)
                self.assertEqual(a['points'], expected)
                self.assertEqual(a.get('catalog_scored', False), expected != 1)
                self.assertIsNone(m['reference_bounds'])
                self.assertEqual(score_lab_results(['Estradiol'], v, c)['score_percent'], expected * 100)
                self.assertEqual(chart_presentation(m, a)[2:], (True, False))
                if expected != 1:
                    self.assertIsNone(lab_assess(value, m)['points'])

    def test_reported_bounds_win_and_ambiguity_remains_unscored(self):
        one = dict(low=dict(value=20, unit='pg/mL'))
        two = dict(low=dict(value=20, unit='pg/mL'), high=dict(value=250, unit='pg/mL'))
        for raw, expected in [(one, .75), (two, .75), ([one, two], None),
                              (dict(low=dict(value=20, unit='pmol/L')), None),
                              (dict(low=dict(value=20), high=dict(value=250), text='30 - 99'), None)]:
            v, _, c = ingest('Women', row('Estradiol', 33, 'pg/mL', reference_range=raw))
            a = assess_result(v['Estradiol'], c['Estradiol'])
            self.assertEqual(a['points'], expected)
            self.assertFalse(a.get('catalog_scored', False))
        v, _, _ = ingest('Women', row('Estradiol', 33, 'pmol/L'))
        self.assertNotIn('Estradiol', v)

    def test_luteal_progesterone_and_other_profiles_unchanged(self):
        v, _, c = ingest('Women', row('Progesterone', 4, 'ng/mL'))
        name = 'Progesterone (Luteal Phase)'
        assessment = assess_result(v[name], c[name])
        self.assertIsNone(assessment['points'])
        self.assertEqual(chart_presentation(c[name], assessment)[2:], (True, True))
        self.assertEqual(score_lab_results([name], v, c)['scored'], 0)
        for group in ('Men', 'Post Menopausal Women'):
            v, _, c = ingest(group, row('Estradiol', 3, 'pg/mL'))
            self.assertIsNone(assess_result(v['Estradiol'], c['Estradiol'])['points'])
