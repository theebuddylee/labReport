"""Reviewed GGT labels and marker-scoped import aliases; never rescale results."""
from copy import deepcopy
import re

from lab_direct_assay_units import build_report_catalog as build_prior_catalog
from lab_marker_matching import (prepare_api_import as prepare_prior_import,
                                 resolve_uploaded_marker as resolve_prior_upload)
from lab_preload import canonical_unit, resolve_api_marker
from lab_reference import parse_interval

REPORT_BUILD = '2026-12-07.5'
GGT = 'Glutamyl Transferase (GGT)'
_A1C_NAMES = (
    'HbA1c', 'Hb A1c', 'Hb-A1c', 'Hgb A1c', 'HgbA1c', 'Hemoglobin A1c',
    'Hemoglobin A1c (HbA1c)', 'Hb A1c Diabetic Assessment', 'Hgb A1c MFr Bld',
    'Hemoglobin A1c/Hemoglobin.total in Blood',
)
_A1C_LOOKUP = {name.casefold() for name in _A1C_NAMES}
A1C_UPLOAD_PATTERN = '(?i:' + '|'.join(re.escape(s) for s in sorted(_A1C_NAMES, key=len, reverse=True)) + ')'
_TSH_EQUIVALENT = frozenset({'uIU/mL', 'u[IU]/mL', 'mIU/L', 'm[IU]/L'})


def is_a1c_name(name):
    return ' '.join(name.casefold().split()) in _A1C_LOOKUP


def uploaded_a1c_unit(trailing_text):
    # Only auto-fill file results with a clearly printed percent unit. Block
    # IFCC values and mixed or absent units rather than guessing a conversion.
    if re.search(r'mmol\s*(?:/|per\s+|·\s*)\s*mol', trailing_text, re.IGNORECASE):
        return 'mmol/mol'
    return '%' if re.search(r'(?<![A-Za-z])%(?![A-Za-z])', trailing_text) else 'N/A'


def _bounds(value):
    p = parse_interval(value) or {}
    return p.get('low'), p.get('high')


def build_report_catalog(raw):
    catalog = build_prior_catalog(raw)
    # These two exact legacy entries have approved relabels, not conversions.
    for group, clinical in [('Men', (0, 65)), ('Women', (9, 48))]:
        info = catalog.get(group, {}).get(GGT, {})
        if (info.get('legacy_marker') == GGT and info.get('optimal_origin') == 'legacy'
                and info.get('units') == 'U/L'
                and info.get('clinical_units') == info.get('optimal_units') == 'ng/mL'
                and _bounds(info.get('clinical_range')) == clinical
                and _bounds(info.get('optimal_range')) == (9, 25)):
            info.update(optimal_units='U/L', clinical_units='U/L',
                        optimal_units_compatible=True, clinical_units_compatible=True)
    return catalog


def _normalized_tsh_row(original, expected):
    row = deepcopy(original)
    for field in ('unit', 'code'):
        if canonical_unit(row.get(field)) in _TSH_EQUIVALENT:
            row[field] = expected
    raw = row.get('reference_range')
    intervals = raw if isinstance(raw, list) else [raw]
    for interval in intervals:
        if not isinstance(interval, dict):
            continue
        for name in ('low', 'high'):
            bound = interval.get(name)
            if not isinstance(bound, dict):
                continue
            supplied = [bound[key] for key in ('unit', 'code') if bound.get(key)]
            if supplied and all(canonical_unit(unit) in _TSH_EQUIVALENT for unit in supplied):
                bound['unit'] = expected
                if bound.get('code'):
                    bound['code'] = expected
            elif supplied and canonical_unit(bound.get('unit')) in _TSH_EQUIVALENT:
                # The legacy parser otherwise prefers unit over code. Keep
                # contradictory metadata as an explicit incompatibility.
                bound['unit'] = 'Incompatible result unit'
    return row


def prepare_api_import(batch, manual_map, catalog, group):
    if not batch:
        return prepare_prior_import(batch, manual_map, catalog, group)
    aliases = dict(manual_map)
    reviewed = []
    expected = catalog.get('TSH', {}).get('units')
    for row in batch['rows']:
        if 'HbA1c' in catalog and is_a1c_name(row['marker']):
            aliases[row['marker']] = 'HbA1c'
        if (canonical_unit(expected) in _TSH_EQUIVALENT
                and resolve_api_marker(row, aliases, catalog) == 'TSH'):
            row = _normalized_tsh_row(row, expected)
        reviewed.append(row)
    return prepare_prior_import(dict(batch, rows=reviewed), aliases, catalog, group)


def resolve_uploaded_marker(name, manual_map, catalog, group, normalize_marker):
    if 'HbA1c' in catalog and is_a1c_name(name):
        return 'HbA1c'
    return resolve_prior_upload(name, manual_map, catalog, group, normalize_marker)


def prepare_uploaded_values(rows):
    from lab_preload import finite_number

    a1c_rows = [row for row in rows if is_a1c_name(row['Marker'])]
    values = {finite_number(row['Value']) for row in a1c_rows if row['Units'] == '%'}
    a1c_valid = (len(values) == 1 and None not in values
                 and all(row['Units'] == '%' for row in a1c_rows))
    return {
        row['Marker']: (None if is_a1c_name(row['Marker']) and not a1c_valid else str(row['Value']))
        for row in rows
    }
