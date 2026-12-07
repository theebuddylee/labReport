"""Accept explicit percent spellings for ChARM Transferrin Saturation."""
from copy import deepcopy

from lab_preload import resolve_api_marker
from lab_reviewed_markers import prepare_api_import as prepare_prior_import

SATURATION = 'Transferrin Saturation'
REPORT_BUILD = '2026-12-07.7'


def _percent(label):
    return isinstance(label, str) and ' '.join(label.casefold().split()) in ('%', 'percent', '% saturation')


def _normalize_quantity(quantity, *, interval=False):
    supplied = [key for key in ('unit', 'code') if quantity.get(key)]
    if interval and supplied and not all(_percent(quantity[k]) for k in supplied):
        # The legacy interval parser prefers a display unit over its code.
        # Keep a disagreement visible rather than letting either field win.
        if any(_percent(quantity[k]) for k in supplied):
            quantity['unit'] = 'Conflicting interval units'
        return
    for key in supplied:
        if _percent(quantity[key]):
            quantity[key] = '%'


def _normalized_saturation(row):
    row = deepcopy(row)
    _normalize_quantity(row)
    raw = row.get('reference_range')
    for interval in raw if isinstance(raw, list) else [raw]:
        if not isinstance(interval, dict):
            continue
        for name in ('low', 'high'):
            bound = interval.get(name)
            if isinstance(bound, dict):
                _normalize_quantity(bound, interval=True)
    return row


def prepare_api_import(batch, manual_map, catalog, group):
    if not batch or catalog.get(SATURATION, {}).get('units') != '%':
        return prepare_prior_import(batch, manual_map, catalog, group)
    rows = [_normalized_saturation(row)
            if resolve_api_marker(row, manual_map, catalog) == SATURATION else row
            for row in batch['rows']]
    return prepare_prior_import(dict(batch, rows=rows), manual_map, catalog, group)
