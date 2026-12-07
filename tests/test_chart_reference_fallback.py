import ast
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import unittest

from lab_chart_display import prepare_api_import, chart_ranges
from lab_reference import assess_result

MARKER = 'Synthetic Marker'
CATALOG = {
    MARKER: dict(units='mg/dL', clinical_units='mg/dL',
                 clinical_range='10 - 20', optimal_range='12 - 18',
                 optimal_units='mg/dL', optimal_origin='legacy')
}


def ref(low=None, high=None, unit='mg/dL', text=None):
    bounds = {}
    if low is not None:
        bounds['low'] = dict(value=low, unit=unit)
    if high is not None:
        bounds['high'] = dict(value=high, unit=unit)
    if text is not None:
        bounds['text'] = text
    return bounds


def row(reference=None, value=15, unit='mg/dL', name=MARKER, **extra):
    return dict(marker=name, value=value, status='final', comparator=None,
                unit=unit, reference_range=reference, **extra)


def ingest(rows, catalog=CATALOG, mapping=None):
    return prepare_api_import(dict(rows=rows, collection='2026-01-01'), mapping or {}, catalog)


class ChartReferenceFallbackTests(unittest.TestCase):
    def chart(self, reference, value=15, **extra):
        values, issues, markers = ingest([row(reference, value=value, **extra)])
        self.assertEqual(issues, [])
        return values[MARKER], markers[MARKER]

    def test_reported_bounded_range_wins_despite_display_text(self):
        value, info = self.chart(ref(9, 24, text='9 to 24 (synthetic lab)'))
        self.assertEqual(chart_ranges(info), ((9, 24), (12, 18), False))
        self.assertEqual(info['clinical_range'], '9 to 24 (synthetic lab)')
        self.assertEqual(assess_result(value, info)['points'], 1)

    def test_both_threshold_directions_restore_whole_catalog_band(self):
        for source, expected in [(ref(low=11, text='>11'), '>11'),
                                 (ref(high=21, text='<21'), '<21')]:
            with self.subTest(source=source):
                value, info = self.chart(source, value=20.5)
                self.assertEqual(info['clinical_range'], expected)
                self.assertEqual(chart_ranges(info), ((10, 20), (12, 18), True))
                no_fallback = dict(info)
                del no_fallback['chart_clinical_fallback']
                self.assertEqual(assess_result(value, info), assess_result(value, no_fallback))
                self.assertEqual(assess_result(value, info)['points'], 0.75)

    def test_omitted_empty_and_explicit_null_reference_are_missing(self):
        for source in (None, {}):
            with self.subTest(source=source):
                value, info = self.chart(source)
                self.assertEqual(chart_ranges(info), ((10, 20), (12, 18), True))
                self.assertIsNone(assess_result(value, info)['clinical'])
        value, info = self.chart(None, value=19)
        self.assertIsNone(assess_result(value, info)['points'])

    def test_ambiguous_conflicting_reversed_and_wrong_unit_never_fall_back(self):
        cases = [
            [ref(8, 30), ref(9, 22)], ref(12, 20, text='13 - 20'),
            ref(25, 20), ref(low=10, unit='mmol/L'),
            ref(text='See reference note'), [],
        ]
        for source in cases:
            with self.subTest(source=source):
                _, info = self.chart(source)
                self.assertEqual(chart_ranges(info), (None, (12, 18), False))

    def test_incompatible_or_missing_result_unit_does_not_preload(self):
        for unit in ('mmol/L', ''):
            values, issues, info = ingest([row(ref(low=9), unit=unit)])
            self.assertNotIn(MARKER, values)
            self.assertFalse(info[MARKER].get('chart_clinical_fallback'))
            self.assertTrue(issues)

    def test_same_scale_spelling_can_use_fallback(self):
        _, info = self.chart(ref(low=9, unit='mg/dl'), unit='mg/dl')
        self.assertEqual(chart_ranges(info), ((10, 20), (12, 18), True))

    def test_disparate_repeated_definitions_do_not_fall_back(self):
        values, issues, info = ingest([row(ref(low=9)), row(ref(high=21))])
        self.assertIn(MARKER, values)
        self.assertIn('Multiple result definitions', info[MARKER]['clinical_range'])
        self.assertEqual(chart_ranges(info[MARKER]), (None, (12, 18), False))

    def test_catalog_must_have_two_bounds_with_compatible_units(self):
        for change in ({'clinical_units':'mmol/L'}, {'clinical_range':'> 9'}):
            catalog = deepcopy(CATALOG)
            catalog[MARKER].update(change)
            _, _, markers = ingest([row(ref(low=9))], catalog)
            self.assertIsNone(chart_ranges(markers[MARKER])[0])

    def test_assay_specific_match_requires_explicit_source_evidence(self):
        catalog = deepcopy(CATALOG)
        catalog[MARKER]['assay_method'] = 'direct'
        for method, allowed in ((None, False), ('indirect assay', False), ('direct assay', True)):
            _, _, markers = ingest([row(ref(low=9), method=method)], catalog)
            self.assertEqual(chart_ranges(markers[MARKER])[2], allowed)

    def test_unscored_percentage_and_unknown_assay_stay_unscored(self):
        for variant in [
            dict(optimal_origin='new', optimal_range='Not established'),
            dict(optimal_identity_confirmed=False, optimal_origin='unresolved'),
        ]:
            catalog = deepcopy(CATALOG)
            catalog[MARKER].update(variant)
            values, _, markers = ingest([row(None)], catalog)
            self.assertIsNone(assess_result(values[MARKER], markers[MARKER])['points'])
            self.assertFalse(chart_ranges(markers[MARKER])[2])

    def test_manual_or_file_path_keeps_configured_range_without_fallback(self):
        self.assertEqual(chart_ranges(CATALOG[MARKER]), ((10, 20), (12, 18), False))

    def test_hot_reload_imports_with_old_modules_already_loaded(self):
        import lab_reference
        import lab_preload
        self.assertFalse(hasattr(lab_reference, 'chart_ranges'))
        app = Path(__file__).resolve().parents[1] / 'LabReportV4.py'
        tree = ast.parse(app.read_text(encoding='utf-8'))
        imports = [n for n in tree.body if isinstance(n, ast.ImportFrom)
                   and n.module in ('lab_reference', 'lab_preload', 'lab_chart_display', 'lab_marker_matching', 'lab_reviewed_markers', 'lab_saturation_import', 'lab_chart_presentation', 'lab_estradiol_scoring')]
        namespace = {}
        exec(compile(ast.Module(body=imports, type_ignores=[]), str(app), 'exec'), namespace)
        self.assertTrue(callable(namespace['chart_presentation']))
        self.assertTrue(callable(namespace['prepare_api_import']))
        self.assertIs(namespace['assess_using_reported_range'], lab_reference.assess_result)
        self.assertIsNot(namespace['prepare_api_import'], lab_preload.prepare_api_import)

    def test_actual_chart_renderer_can_export_synthetic_fallback(self):
        try:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
        except ImportError:
            self.skipTest('Matplotlib unavailable')
        app = Path(__file__).resolve().parents[1] / 'LabReportV4.py'
        tree = ast.parse(app.read_text(encoding='utf-8'))
        chart = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name == 'create_range_chart')
        namespace = dict(plt=plt, in_range_color='#FFA500',
                         PRIMARY_COLOR='#06B6D4', vibrant_red='#FF5555')
        exec(compile(ast.Module(body=[chart], type_ignores=[]), str(app), 'exec'), namespace)
        create = namespace['create_range_chart']
        value, info = self.chart(ref(low=10))
        clinical, optimal, used = chart_ranges(info)
        self.assertTrue(used)
        fig = create(MARKER, 'mg/dL', clinical, optimal, value)
        try:
            self.assertEqual([t.get_text() for t in fig.axes[0].legend_.get_texts()],
                             ['Clinical Range', 'Optimal Range', 'Your Value'])
            data = BytesIO()
            fig.savefig(data, format='pdf')
            self.assertTrue(data.getvalue().startswith(b'%PDF-'))
        finally:
            plt.close(fig)
        self.assertIsNone(create(MARKER, 'mg/dL', None, optimal, value))
