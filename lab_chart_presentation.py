"""Choose PDF chart display without changing the report's assessment."""
from lab_chart_display import chart_ranges

REPORT_BUILD = '2026-12-07.8'


def chart_presentation(info, assessment):
    clinical, optimal, catalog_band = chart_ranges(info)
    if clinical is None or optimal is None:
        return None
    unscored = assessment['points'] is None
    if unscored and not (
        catalog_band
        and info.get('optimal_units_compatible', True)
        and info.get('optimal_identity_confirmed', True)
        and info.get('optimal_origin') not in ('new', 'unresolved')
        and assessment['clinical'] is None
    ):
        return None
    return clinical, optimal, catalog_band, unscored
