"""Correct the verified Labcorp Direct Assay unit labels in this report only."""
from lab_catalog import build_lab_catalog
from lab_reference import parse_interval

REPORT_BUILD = '2026-12-07.4'
DIRECT = 'Free Testosterone (Direct assay)'
_EXPECTED = {
    'Men': ('Free Testosterone (LabCorp EIA)', (6.8, 21.5), (18.0, 27.0)),
    'Women': ('Free Testosterone (Lab Corp)', (0.0, 4.2), (2.0, 4.2)),
    'Post Menopausal Women': ('Free Testosterone (Lab Corp)', (0.0, 4.2), (2.0, 4.2)),
}


def _bounds(value):
    parsed = parse_interval(value) or {}
    return parsed.get('low'), parsed.get('high')


def build_report_catalog(raw_catalog):
    catalog = build_lab_catalog(raw_catalog)
    for group, (source, clinical, optimal) in _EXPECTED.items():
        info = catalog.get(group, {}).get(DIRECT, {})
        # Exact known mislabeled source only. Fail closed if the shared catalog
        # later changes the assay, range, or units. Never multiply raw values.
        if (info.get('legacy_marker') == source
                and info.get('assay_method') == 'direct'
                and info.get('optimal_origin') == 'legacy'
                and info.get('units') == 'pg/mL'
                and info.get('clinical_units') == info.get('optimal_units') == 'ng/dL'
                and _bounds(info.get('clinical_range')) == clinical
                and _bounds(info.get('optimal_range')) == optimal):
            info.update(clinical_units='pg/mL', optimal_units='pg/mL',
                        clinical_units_compatible=True, optimal_units_compatible=True)
    return catalog
