"""Explicit, profile-scoped aliases; leave catalog labels and ranges untouched."""
import re

from lab_chart_display import prepare_api_import as prepare_chart_import

MATCHING_BUILD = "2026-12-07.3"

_HEMATOCRIT_NAMES = frozenset({
    'hematocrit', 'hematocri', 'hematocrit (hct)', 'hct', 'hct vfr bld auto',
})
_LUTEAL_NAMES = frozenset({
    'progesterone', 'progesterone (luteal phase)',
})


def _profile_alias(name, group, catalog):
    label = ' '.join(name.casefold().split())
    if label in _HEMATOCRIT_NAMES:
        target = {
            'Women': 'Hematocrit (Hct)',
            'Post Menopausal Women': 'Hematocrit (Hct)',
            'Men': 'Hematocrit',
        }.get(group)
    elif group == 'Women' and label in _LUTEAL_NAMES:
        # Clinic protocol: standard progesterone testing in this profile is luteal.
        # Do not use that target for another profile or an explicitly different phase.
        target = 'Progesterone (Luteal Phase)'
    else:
        target = None
    return target if target in catalog else None


def prepare_api_import(batch, manual_map, catalog, group):
    aliases = dict(manual_map)
    if batch:
        for row in batch['rows']:
            name = row['marker']
            target = _profile_alias(name, group, catalog)
            if target is not None:
                aliases[name] = target
    # Pass original rows to the existing importer: preserve source names, reported
    # intervals, strict unit validation and detection of conflicting results.
    return prepare_chart_import(batch, aliases, catalog)


def resolve_uploaded_marker(name, manual_map, catalog, group, normalize_marker):
    target = _profile_alias(name, group, catalog) or manual_map.get(name, name)
    if target in catalog:
        return target
    # The legacy upload normalizer drops parentheses, which would erase an explicit
    # phase label. Leave unknown progesterone variants for manual review.
    if re.match(r'^progesterone\b', name.strip(), flags=re.IGNORECASE):
        return None
    matches = [marker for marker in catalog if normalize_marker(marker) == normalize_marker(name)]
    return matches[0] if len(matches) == 1 else None
