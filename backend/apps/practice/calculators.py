"""Hesaplama Araçları (product.md §8.6) — pure calculation functions.

Deliberately does NOT hardcode current-year statutory rates/tariffs (Avukatlık
Asgari Ücret Tarifesi brackets, yasal faiz oranı, harç oranı) as if they were
verified current fact — this product's entire premise is not asserting legal
information it can't ground (product.md §5.1), and that standard applies to
its own utility tools, not just the AI. Rates are user-supplied or ship as
clearly-labeled illustrative examples the UI must caveat, never presented as
today's authoritative figure. The math itself (tiered brackets, day-count
interest) is genuine and correct; the rate table is not the thing being sold.
"""

from dataclasses import dataclass
from datetime import date


@dataclass
class Bracket:
    upper_bound: float | None  # None = no upper bound (final open bracket)
    rate_percent: float


# Illustrative only — shape of a nispi vekalet ücreti tariff (decreasing
# marginal rate as dava değeri rises), NOT this year's actual AAÜT figures.
# Must ship with a "bu örnek bir tarifedir, güncel tarifeyi doğrulayın" notice
# wherever it's used (frontend CalculatorsView.vue enforces this).
EXAMPLE_VEKALET_BRACKETS: list[Bracket] = [
    Bracket(upper_bound=100_000, rate_percent=16),
    Bracket(upper_bound=300_000, rate_percent=15),
    Bracket(upper_bound=600_000, rate_percent=14),
    Bracket(upper_bound=1_000_000, rate_percent=14.7),
    Bracket(upper_bound=None, rate_percent=10),
]


def calculate_nispi_vekalet_ucreti(dava_degeri: float, brackets: list[Bracket] | None = None) -> dict:
    """Cumulative tiered-bracket calculation (tax-bracket-style arithmetic):
    each bracket's rate applies only to the slice of dava_degeri within it."""

    brackets = brackets or EXAMPLE_VEKALET_BRACKETS
    remaining = dava_degeri
    lower = 0.0
    total = 0.0
    breakdown = []

    for bracket in brackets:
        if remaining <= 0:
            break
        slice_amount = remaining if bracket.upper_bound is None else min(remaining, bracket.upper_bound - lower)
        slice_amount = max(slice_amount, 0)
        fee = slice_amount * bracket.rate_percent / 100
        if slice_amount > 0:
            breakdown.append({
                'from': lower, 'to': (lower + slice_amount), 'rate_percent': bracket.rate_percent, 'fee': round(fee, 2),
            })
        total += fee
        remaining -= slice_amount
        lower += slice_amount

    return {'dava_degeri': dava_degeri, 'total_fee': round(total, 2), 'breakdown': breakdown}


def calculate_yasal_faiz(principal: float, annual_rate_percent: float, start_date: date, end_date: date) -> dict:
    """Simple day-count interest: principal × rate × (days/365). The rate is
    always caller-supplied — yasal faiz / avans faiz oranı changes and this
    function makes no claim about what today's published rate is."""

    if end_date < start_date:
        raise ValueError('end_date, start_date’den önce olamaz.')
    days = (end_date - start_date).days
    interest = principal * (annual_rate_percent / 100) * (days / 365)
    return {
        'principal': principal, 'annual_rate_percent': annual_rate_percent,
        'days': days, 'interest': round(interest, 2), 'total': round(principal + interest, 2),
    }


def calculate_icra_harci(tutar: float, rate_percent: float) -> dict:
    """Flat-percentage charge — used for tahsil harcı / peşin harç style
    calculations where the caller supplies the applicable rate."""

    harc = tutar * rate_percent / 100
    return {'tutar': tutar, 'rate_percent': rate_percent, 'harc': round(harc, 2)}


CALCULATORS = {
    'nispi_vekalet_ucreti': calculate_nispi_vekalet_ucreti,
    'yasal_faiz': calculate_yasal_faiz,
    'icra_harci': calculate_icra_harci,
}
