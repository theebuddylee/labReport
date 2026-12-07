from copy import deepcopy
import unittest

from lab_saturation_import import SATURATION, prepare_api_import
from lab_chart_display import chart_ranges
from test_reviewed_markers import CATALOG, app, row


def ingest(group, *rows):
    return prepare_api_import(dict(collection='2026-12-07', rows=list(rows)),
                              app['manual_map'], CATALOG[group], group)


class SaturationUnitsTests(unittest.TestCase):
    def test_percent_synonyms_and_bounds_without_mutation_or_scaling(self):
        for group in CATALOG:
            for unit, code in [('%', None), ('percent', '%'), (' PERCENT ', None), (None, '%'), ('% Saturation', '%'), ('%  SATURATION', None)]:
                r = row('Iron Saturation', 32, unit, code=code, reference_range=[
                    dict(low=dict(value=15, unit='percent'), high=dict(value=55, code='%'))])
                original = deepcopy(r)
                values, notes, catalog = ingest(group, r)
                self.assertEqual(values, {SATURATION: 32})
                self.assertEqual(notes, [])
                self.assertEqual(chart_ranges(catalog[SATURATION])[0], (15, 55))
                self.assertEqual(r, original)

    def test_missing_fraction_or_conflicting_unit_metadata_rejected(self):
        for unit, code in [(None, None), ('1', None), ('fraction', None), ('percent', '1'), ('ug/dL', '%')]:
            values, notes, _ = ingest('Women', row(SATURATION, .32, unit, code=code))
            self.assertFalse(values)
            self.assertIn('unit is missing or differs', notes[0])
        _, _, catalog = ingest('Women', row(SATURATION, 32, '%', reference_range=dict(
            low=dict(value=15, unit='percent', code='1'), high=dict(value=55, code='%'))))
        self.assertIn('Reference-unit mismatch', catalog[SATURATION]['clinical_range'])

    def test_serum_iron_is_separate_and_keeps_duplicate_safeguard(self):
        v, notes, _ = ingest('Women', row('Iron', 75, 'ug/dL'), row('Iron, Serum', 93, 'µg/dL'),
                             row('Iron Saturation', 32, 'percent'))
        self.assertEqual(v, {SATURATION: 32})
        self.assertIn('Iron: multiple conflicting values', notes[0])
        self.assertFalse(ingest('Women', row('Iron, Serum', 32, 'percent'))[0])
        self.assertEqual(ingest('Women', row('Iron', 75, 'ug/dL'),
                                row('Iron, Serum', 75, 'µg/dL'))[0], {'Iron': 75.0})

    def test_alternate_display_unit_exposes_real_conflict(self):
        rows = [row('Iron Saturation', 31, '% Saturation'),
                row('Iron Saturation', 44, '%', reference_range=dict(
                    low=dict(value=15, unit='%'), high=dict(value=55, unit='%'))),
                row('Transferrin', 220, 'mg/dL')]
        values, notes, _ = ingest('Women', *rows)
        self.assertNotIn(SATURATION, values)
        self.assertIn('Transferrin Saturation: multiple conflicting values', notes[0])
        self.assertNotIn('unit is missing', ' '.join(notes))
        self.assertEqual(values, {'Transferrin': 220.0})
