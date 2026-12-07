import ast
from io import BytesIO
from pathlib import Path
import unittest

from lab_chart_presentation import chart_presentation
from lab_reference import assess_result, score_lab_results
from test_saturation_units import ingest
from test_reviewed_markers import row


class PresentationTests(unittest.TestCase):
    def test_hormone_catalog_bands_draw_without_changing_score(self):
        for name, marker, value, unit, band in (
            ('Estradiol', 'Estradiol', 33, 'pg/mL', (43.8, 211.0)),
            ('Progesterone', 'Progesterone (Luteal Phase)', 4, 'ng/mL', (1.8, 23.9)),
        ):
            for reference in (None, {}, dict(low=dict(value=1, unit=unit))):
                values, _, markers = ingest('Women', row(name, value, unit, reference_range=reference))
                assessment = assess_result(values[marker], markers[marker])
                scored = bool(reference and 'low' in reference)
                self.assertEqual(assessment['points'], 0.75 if scored else None)
                self.assertEqual(score_lab_results([marker], values, markers)['scored'], int(scored))
                self.assertEqual(chart_presentation(markers[marker], assessment)[0], band)
                self.assertEqual(chart_presentation(markers[marker], assessment)[2:], (True, not scored))

    def test_unusable_multigroup_and_unit_mismatched_intervals_remain_held(self):
        for raw in ([dict(low=dict(value=1)), dict(low=dict(value=2))],
                    dict(low=dict(value=1, unit='pmol/L')),
                    dict(low=dict(value=1), high=dict(value=100), text='2 - 100')):
            v, _, cat = ingest('Women', row('Estradiol', 33, 'pg/mL', reference_range=raw))
            self.assertIsNone(chart_presentation(cat['Estradiol'], assess_result(v['Estradiol'], cat['Estradiol'])))
        v, _, cat = ingest('Women', row('Estradiol', 33, 'pg/mL', reference_range=dict(
            low=dict(value=20, unit='pg/mL'), high=dict(value=200, unit='pg/mL'))))
        self.assertEqual(chart_presentation(cat['Estradiol'], assess_result(v['Estradiol'], cat['Estradiol']))[2:],
                         (False, False))

    def test_actual_plot_has_gray_unscored_value_and_catalog_label(self):
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        script = Path(__file__).resolve().parents[1] / 'LabReportV4.py'
        tree = ast.parse(script.read_text())
        func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'create_range_chart')
        scope = dict(plt=plt, in_range_color='#FFA500', PRIMARY_COLOR='#06B6D4', vibrant_red='#FF5555')
        exec(compile(ast.Module(body=[func], type_ignores=[]), str(script), 'exec'), scope)
        fig = scope['create_range_chart']('Estradiol', 'pg/mL', (43.8, 211), (50, 211), 33,
                                          catalog_band=True, unscored=True)
        try:
            self.assertEqual(fig.axes[0].lines[0].get_color(), '#555555')
            self.assertEqual([t.get_text() for t in fig.axes[0].legend_.get_texts()],
                             ['Catalog Clinical Range', 'Optimal Range', 'Your Value (unscored)'])
            f = BytesIO()
            fig.savefig(f, format='pdf')
            self.assertTrue(f.getvalue().startswith(b'%PDF-'))
        finally:
            plt.close(fig)
