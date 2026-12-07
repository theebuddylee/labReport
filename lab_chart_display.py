"""Plot fallback isolated from the live API/scoring modules for safe hot reload."""

import re

from lab_preload import prepare_api_import as prepare_base_import
from lab_preload import resolve_api_marker, units_match
from lab_reference import numeric, parse_interval

CHART_BUILD = "2026-12-07.2"


def chart_bounds(bounds):
    """Return two finite, ordered bounds; a threshold is not a band."""
    if not isinstance(bounds, dict):
        return None
    low, high = numeric(bounds.get('low')), numeric(bounds.get('high'))
    return (low, high) if low is not None and high is not None and low <= high else None


def chart_ranges(info):
    """Choose plotting ranges without changing the assessment."""
    if not info.get('clinical_units_compatible', True):
        return None, None, False
    reference = (info['reference_bounds'] if 'reference_bounds' in info
                 else parse_interval(info.get('clinical_range')))
    clinical = chart_bounds(reference)
    fallback = chart_bounds(info.get('chart_clinical_fallback')) if clinical is None else None
    optimal = (info.get('optimal_reference_bounds') if info.get('optimal_origin') == 'new'
               else parse_interval(info.get('optimal_range')))
    return clinical if clinical is not None else fallback, chart_bounds(optimal), fallback is not None


def catalog_chart_fallback(marker, row, reference, info, result_unit):
    """Use the full configured range only for clean missing or one-sided API bounds."""
    bounds = reference.get('reference_bounds')
    if bounds is None:
        raw = row.get('reference_range')
        if not ((raw is None and reference.get('clinical_range') == 'Not supplied')
                or (raw == {} and reference.get('clinical_range') == 'Not established')):
            return None
    elif (bounds.get('low') is None) == (bounds.get('high') is None):
        return None
    if (info.get('optimal_origin') in ('new', 'unresolved')
            or not info.get('optimal_identity_confirmed', True)
            or not info.get('clinical_units_compatible', True)):
        return None
    # Require source evidence for an assay-specific match, not a catalog default.
    assay = info.get('assay_method')
    if assay:
        reported_method = str(row.get('method') or '').strip().casefold()
        pattern = r'(?<!\w)' + re.escape(assay.casefold()) + r'(?!\w)'
        source_marker = str(row.get('marker') or '').casefold()
        if not re.search(pattern, reported_method or source_marker):
            return None
    catalog_unit = info.get('clinical_units') or info.get('units')
    if not result_unit or not catalog_unit or not units_match(marker, [catalog_unit], result_unit):
        return None
    catalog_bounds = parse_interval(info.get('clinical_range'))
    return catalog_bounds if chart_bounds(catalog_bounds) is not None else None


def prepare_api_import(batch, manual_map, catalog):
    """Add plotting metadata after the unchanged preload and validation path."""
    values, issues, enriched = prepare_base_import(batch, manual_map, catalog)
    if not batch:
        return values, issues, enriched
    by_marker = {}
    for row in batch['rows']:
        marker = resolve_api_marker(row, manual_map, catalog)
        if marker in values:
            by_marker.setdefault(marker, []).append(row)
    for marker, rows in by_marker.items():
        info = enriched[marker]
        if 'source_marker' not in info:
            # No verified unique reference definition was applied by the importer.
            continue
        candidates = [
            catalog_chart_fallback(marker, row, info, catalog[marker],
                                   row.get('unit') or row.get('code'))
            for row in rows
        ]
        if candidates[0] is not None and all(c == candidates[0] for c in candidates):
            info['chart_clinical_fallback'] = candidates[0]
    return values, issues, enriched
