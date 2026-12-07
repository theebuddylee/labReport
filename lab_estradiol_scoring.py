"""Apply the approved Women Estradiol scoring fallback without replacing lab data."""
from lab_chart_display import chart_bounds
from lab_reference import assess_result as assess_using_reported_range
from lab_reference import score_lab_results as score_using_ranges
from lab_saturation_import import prepare_api_import as prepare_prior_import

REPORT_BUILD = '2026-12-07.9'


def prepare_api_import(batch, manual_map, catalog, group):
    values, notes, enriched = prepare_prior_import(batch, manual_map, catalog, group)
    marker = 'Estradiol'
    if group == 'Women' and marker in values:
        info = enriched[marker]
        band = info.get('chart_clinical_fallback')
        # Only a clean absence qualifies. A reported bound, disagreement,
        # assay variant or genuinely unusable range does not get replaced.
        if ('reference_bounds' in info and info['reference_bounds'] is None
                and info['clinical_range'] in ('Not supplied', 'Not established')
                and chart_bounds(band) == (43.8, 211.0)
                and info.get('units') == info.get('optimal_units') == 'pg/mL'
                and info.get('optimal_identity_confirmed', True)
                and info.get('optimal_units_compatible', True)
                and info.get('clinical_units_compatible', True)
                and info.get('optimal_origin') == 'legacy'):
            info['catalog_scoring_bounds'] = band
    return values, notes, enriched


def _scoring_info(info):
    ref = info.get('catalog_scoring_bounds')
    return dict(info, reference_bounds=ref) if ref else info


def assess_result(value, info):
    original = assess_using_reported_range(value, info)
    if original['points'] is not None or not info.get('catalog_scoring_bounds'):
        return original
    backed = assess_using_reported_range(value, _scoring_info(info))
    return dict(backed, catalog_scored=True) if backed['points'] is not None else backed


def score_lab_results(markers, values, catalog):
    scoring_catalog = {marker: _scoring_info(catalog[marker]) for marker in markers}
    return score_using_ranges(markers, values, scoring_catalog)
