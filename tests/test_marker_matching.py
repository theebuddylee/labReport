import ast
import json
from pathlib import Path
import re
import unittest

from lab_catalog import build_lab_catalog
from lab_marker_matching import prepare_api_import, resolve_uploaded_marker
from lab_chart_display import chart_ranges
from lab_reference import assess_result

ROOT = Path(__file__).resolve().parents[1]
fixture = ROOT / 'tests/fixtures/optimal_ranges_before_preload.json'
CATALOG = build_lab_catalog(json.loads(fixture.read_text())['catalog'])
tree = ast.parse((ROOT / 'LabReportV4.py').read_text())
names = {'filter_metadata', 'parse_marker_values', 'normalize_marker'}
nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
         or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'manual_map' for t in n.targets))]
from lab_reviewed_markers import A1C_UPLOAD_PATTERN, is_a1c_name, uploaded_a1c_unit
app = {'re': re, 'A1C_UPLOAD_PATTERN': A1C_UPLOAD_PATTERN, 'is_a1c_name': is_a1c_name,
       'uploaded_a1c_unit': uploaded_a1c_unit}
exec(compile(ast.Module(body=nodes, type_ignores=[]), 'LabReportV4.py', 'exec'), app)


def row(name, value, unit, interval=None):
    return dict(marker=name, value=value, unit=unit, status='final', comparator=None,
                reference_range=interval, coding=[])


def ingest(group, *rows):
    return prepare_api_import(dict(rows=rows, collection='2026-01-01'),
                              app['manual_map'], CATALOG[group], group)


def upload(group, text):
    parsed = app['parse_marker_values'](app['filter_metadata'](text))
    return [resolve_uploaded_marker(r['Marker'], app['manual_map'], CATALOG[group], group,
                                    app['normalize_marker']) for r in parsed]


class MarkerMatchingTests(unittest.TestCase):
    def test_hematocrit_uses_existing_key_in_every_profile(self):
        for group in CATALOG:
            expected = 'Hematocrit' if group == 'Men' else 'Hematocrit (Hct)'
            for source in ('Hematocrit', 'hematocri', 'Hematocrit (Hct)', 'Hct VFr Bld Auto', 'HCT'):
                with self.subTest(group=group, source=source):
                    values, warnings, _ = ingest(group, row(source, 42, '%'))
                    self.assertEqual(values, {expected: 42.0})
                    self.assertFalse(warnings)
                    self.assertEqual(upload(group, f'{source} 42 %'), [expected])

    def test_women_use_existing_luteal_optimal_target_and_show_reported_interval(self):
        marker = 'Progesterone (Luteal Phase)'
        bounds = dict(low=dict(value=2, unit='ng/mL'), high=dict(value=24, unit='ng/mL'))
        values, warnings, catalog = ingest('Women', row('Progesterone', 12, 'ng/mL', bounds))
        self.assertFalse(warnings)
        self.assertEqual(values, {marker: 12.0})
        self.assertEqual(catalog[marker]['source_marker'], 'Progesterone')
        self.assertEqual(catalog[marker]['optimal_range'], CATALOG['Women'][marker]['optimal_range'])
        self.assertIsNotNone(assess_result(values[marker], catalog[marker])['points'])
        self.assertEqual(chart_ranges(catalog[marker])[0], (2, 24))
        self.assertEqual(upload('Women', 'Progesterone 12 ng/mL'), [marker])
        self.assertEqual(upload('Women', 'Progesterone (Luteal Phase) 12 ng/mL'), [marker])

    def test_explicit_other_phases_and_lookalike_do_not_get_luteal_target(self):
        for source in ('Progesterone (Follicular Phase)', 'Progesterone (Pregnancy)',
                       '17-OH Progesterone'):
            self.assertNotIn('Progesterone (Luteal Phase)', ingest('Women', row(source, 12, 'ng/mL'))[0])
        self.assertEqual(upload('Women', 'Progesterone (Follicular Phase) 12 ng/mL'), [None])

    def test_non_women_profiles_keep_current_progesterone(self):
        for group, unit in [('Men', 'ng/dL'), ('Post Menopausal Women', 'ng/mL')]:
            self.assertEqual(ingest(group, row('Progesterone', 12, unit))[0], {'Progesterone': 12.0})
            self.assertEqual(upload(group, 'Progesterone 12 ' + unit), ['Progesterone'])
            self.assertEqual(upload(group, 'Progesterone (Luteal Phase) 12 ' + unit), [None])

    def test_incompatible_units_still_warn_and_never_convert(self):
        for source, unit in [('Hematocrit', 'L/L'), ('Progesterone', 'ng/dL'), ('Progesterone', None)]:
            values, warnings, _ = ingest('Women', row(source, 1, unit))
            self.assertFalse(values)
            self.assertIn('unit is missing or differs', warnings[0])

    def test_conflicting_api_alias_values_are_not_preloaded(self):
        values, warnings, _ = ingest('Women', row('Hematocrit', 40, '%'), row('HCT', 42, '%'))
        self.assertFalse(values)
        self.assertIn('multiple conflicting values', warnings[0])


if __name__ == '__main__':
    unittest.main()
