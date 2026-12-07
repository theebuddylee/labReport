from copy import deepcopy
import unittest

from lab_direct_assay_units import build_report_catalog as prior_catalog
from lab_reviewed_markers import (GGT, _A1C_NAMES, build_report_catalog,
                                  prepare_api_import, prepare_uploaded_values, resolve_uploaded_marker)
from lab_chart_display import chart_ranges
from lab_reference import assess_result
from test_marker_matching import app
from test_direct_assay_units import BASE

CATALOG = build_report_catalog(BASE)


def row(name, value, unit, **extra):
    return dict(marker=name, value=value, unit=unit, status='final', comparator=None, **extra)


def import_rows(group, *rows):
    return prepare_api_import(dict(collection='2026-12-01', rows=list(rows)),
                              app['manual_map'], CATALOG[group], group)


class ReviewedMarkerTests(unittest.TestCase):
    def test_ggt_preserves_approved_ranges_and_reported_reference(self):
        for group in CATALOG:
            old = prior_catalog(BASE)[group][GGT]
            current = CATALOG[group][GGT]
            self.assertEqual(current['optimal_range'], old['optimal_range'])
            self.assertEqual(current['clinical_range'], old['clinical_range'])
            self.assertEqual(current['optimal_units'], 'U/L')
            for unit in ('U/L', 'IU/L', '[IU]/L'):
                r = row('GGT', 15, unit, reference_range=dict(low=dict(value=2, unit='IU/L'),
                                                             high=dict(value=60, unit='U/L')))
                values, notes, catalog = import_rows(group, r)
                self.assertEqual(values, {GGT: 15})
                self.assertEqual(notes, [])
                self.assertEqual(chart_ranges(catalog[GGT])[0], (2, 60))
                self.assertEqual(assess_result(values[GGT], catalog[GGT])['category'], 'optimal')
            self.assertFalse(import_rows(group, row('GGT', 15, 'ng/mL'))[0])

    def test_a1c_exact_allowlist_across_profiles(self):
        for group in CATALOG:
            for name in _A1C_NAMES:
                values, notes, _ = import_rows(group, row(name.upper(), 5.3, '%'))
                self.assertEqual(values, {'HbA1c': 5.3})
                self.assertFalse(notes)

    def test_a1c_bad_units_and_lookalikes_rejected(self):
        for name, unit in [('Hemoglobin A1C', 'mmol/mol'), ('Hemoglobin A2', '%'),
                           ('Hemoglobin S', '%'), ('Hgb A1c estimated glucose', 'mg/dL')]:
            self.assertNotIn('HbA1c', import_rows('Women', row(name, 35, unit))[0])

    def test_a1c_file_parser_requires_printed_percent(self):
        for name in _A1C_NAMES:
            parsed = app['parse_marker_values'](app['filter_metadata'](f'{name.upper()} 01 5.3 %'))
            self.assertEqual(len(parsed), 1, name)
            self.assertEqual(prepare_uploaded_values(parsed), {name.upper(): '5.3'})
            self.assertEqual(resolve_uploaded_marker(name.upper(), app['manual_map'], CATALOG['Women'],
                                                    'Women', app['normalize_marker']), 'HbA1c')
        for line in ('Hgb A1c 42 mmol/mol', 'Hgb A1c 42 mmol/mol 6.0%', 'Hgb A1c 6.0'):
            parsed = app['parse_marker_values'](app['filter_metadata'](line))
            self.assertEqual(prepare_uploaded_values(parsed), {'Hgb A1c': None}, line)
        for pair in ('Hgb A1c 5.1 %\nHemoglobin A1C 5.3 %', 'Hgb A1c 5.1 %\nHgb A1c 5.3 %'):
            parsed = app['parse_marker_values'](app['filter_metadata'](pair))
            self.assertEqual(len(parsed), 2)
            self.assertTrue(all(v is None for v in prepare_uploaded_values(parsed).values()))

    def test_tsh_equivalent_units_on_value_and_both_interval_bounds(self):
        for group in CATALOG:
            for unit in ('µIU/mL', 'μIU/mL', 'uIU/mL', 'u[IU]/mL', 'mIU/L', 'm[IU]/L'):
                r = row('TSH', 1.5, unit, code='m[IU]/L',
                        reference_range=[dict(low=dict(value=.4, code='u[IU]/mL'),
                                              high=dict(value=4, unit='mIU/L'))])
                original = deepcopy(r)
                values, notes, catalog = import_rows(group, r)
                self.assertEqual(values, {'TSH': 1.5})
                self.assertEqual(notes, [])
                self.assertEqual(chart_ranges(catalog['TSH'])[0], (.4, 4))
                self.assertEqual(r, original)

    def test_tsh_rejects_wrong_scale_and_conflicting_unit_metadata(self):
        for unit in ('IU/L', 'mIU/mL', 'uIU/L', 'MIU/L', None):
            self.assertFalse(import_rows('Women', row('TSH', 1.5, unit))[0])
        self.assertFalse(import_rows('Women', row('TSH', 1.5, 'µIU/mL', code='IU/L'))[0])
        r = row('TSH', 1.5, 'µIU/mL', reference_range=dict(low=dict(value=.4, unit='µIU/mL', code='IU/L')))
        _, _, catalog = import_rows('Women', r)
        self.assertIsNone(chart_ranges(catalog['TSH'])[0])
        self.assertIn('Reference-unit mismatch', catalog['TSH']['clinical_range'])
        self.assertFalse(import_rows('Women', row('Estradiol', 1.5, 'mIU/L'))[0])
