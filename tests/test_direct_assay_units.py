import json
from copy import deepcopy
from pathlib import Path
import unittest

from lab_catalog import build_lab_catalog
from lab_chart_display import chart_ranges
from lab_direct_assay_units import build_report_catalog, DIRECT
from lab_marker_matching import prepare_api_import
from lab_reference import assess_result

BASE = json.loads((Path(__file__).parent / 'fixtures/optimal_ranges_before_preload.json').read_text())['catalog']
VALUES = {'Men': 20, 'Women': 3, 'Post Menopausal Women': 3}
TARGETS = {'Men': (18, 27), 'Women': (2, 4.2), 'Post Menopausal Women': (2, 4.2)}


class DirectAssayUnitsTests(unittest.TestCase):
    def test_only_direct_assay_labels_change_and_ranges_chart(self):
        original = build_lab_catalog(BASE)
        corrected = build_report_catalog(BASE)
        for group, value in VALUES.items():
            fresh = corrected[group][DIRECT]
            old = original[group][DIRECT]
            self.assertEqual(fresh, dict(old, clinical_units='pg/mL', optimal_units='pg/mL',
                                         clinical_units_compatible=True, optimal_units_compatible=True))
            self.assertEqual(chart_ranges(fresh)[1], TARGETS[group])
            self.assertEqual(assess_result(value, fresh)['category'], 'optimal')
            self.assertEqual({k:v for k,v in corrected[group].items() if k != DIRECT},
                             {k:v for k,v in original[group].items() if k != DIRECT})

    def test_matching_pgml_api_value_scores_and_nGdl_is_not_rescaled(self):
        source = 'Free Testosterone (Direct)'
        for group, value in VALUES.items():
            def ingest(unit):
                row = dict(marker=source, value=value, unit=unit, status='final', comparator=None,
                           reference_range=dict(low=dict(value=0, unit=unit), high=dict(value=30, unit=unit)))
                return prepare_api_import(dict(collection='2026-12-01', rows=[row]), {},
                                          build_report_catalog(BASE)[group], group)
            values, notes, profile = ingest('pg/mL')
            self.assertEqual(values, {DIRECT: value})
            self.assertEqual(notes, [])
            self.assertEqual(assess_result(values[DIRECT], profile[DIRECT])['category'], 'optimal')
            self.assertEqual(chart_ranges(profile[DIRECT]), ((0, 30), TARGETS[group], False))
            values, _, profile = ingest('ng/dL')
            self.assertEqual(values, {DIRECT: value})
            self.assertIsNone(assess_result(values[DIRECT], profile[DIRECT])['points'])

    def test_unrecognized_catalog_ranges_are_not_relabeled(self):
        base = deepcopy(BASE)
        base['Men']['Free Testosterone (LabCorp EIA)']['optimal_range'] = '4 - 9'
        self.assertEqual(build_report_catalog(base)['Men'][DIRECT], build_lab_catalog(base)['Men'][DIRECT])
