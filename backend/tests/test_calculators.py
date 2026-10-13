"""Expected values here were worked out by hand, not by running the code."""

from datetime import date

import pytest

from apps.practice.calculators import (
    Bracket,
    calculate_icra_harci,
    calculate_nispi_vekalet_ucreti,
    calculate_yasal_faiz,
)
from apps.practice.models import FeeCalculation

C = '/api/v1/practice/calculators'

# Example brackets shipped with the app: 16% to 100k, 15% to 300k, 14% to
# 600k, 14.7% to 1M, 10% above.


# --- nispi vekalet ücreti ----------------------------------------------------

@pytest.mark.parametrize('dava_degeri,expected', [
    (0, 0),
    (50_000, 8_000),             # 50k × 16%
    (100_000, 16_000),           # exactly the first boundary
    (100_000.01, 16_000),        # one kuruş into the second bracket: + 0.0015, rounds away
    (250_000, 38_500),           # 16,000 + 150k × 15%
    (300_000, 46_000),           # 16,000 + 200k × 15%
    (600_000, 88_000),           # + 300k × 14%
    (1_000_000, 146_800),        # + 400k × 14.7%
    (2_000_000, 246_800),        # + 1M × 10%
])
def test_vekalet_ucreti_totals(dava_degeri, expected):
    assert calculate_nispi_vekalet_ucreti(dava_degeri)['total_fee'] == expected


def test_vekalet_ucreti_breakdown_lists_only_the_brackets_reached():
    result = calculate_nispi_vekalet_ucreti(250_000)
    assert result['breakdown'] == [
        {'from': 0.0, 'to': 100_000.0, 'rate_percent': 16, 'fee': 16_000.0},
        {'from': 100_000.0, 'to': 250_000.0, 'rate_percent': 15, 'fee': 22_500.0},
    ]


def test_vekalet_ucreti_breakdown_sums_to_the_total():
    result = calculate_nispi_vekalet_ucreti(1_750_000)
    assert sum(row['fee'] for row in result['breakdown']) == pytest.approx(result['total_fee'])


def test_vekalet_ucreti_with_custom_brackets():
    brackets = [Bracket(upper_bound=1_000, rate_percent=10), Bracket(upper_bound=None, rate_percent=5)]
    assert calculate_nispi_vekalet_ucreti(3_000, brackets)['total_fee'] == 200  # 100 + 2,000 × 5%


# --- yasal faiz --------------------------------------------------------------

def test_yasal_faiz_for_a_full_non_leap_year():
    result = calculate_yasal_faiz(10_000, 9, date(2023, 1, 1), date(2024, 1, 1))
    assert (result['days'], result['interest'], result['total']) == (365, 900.0, 10_900.0)


def test_yasal_faiz_counts_the_leap_day():
    result = calculate_yasal_faiz(10_000, 9, date(2024, 1, 1), date(2025, 1, 1))
    assert result['days'] == 366
    assert result['interest'] == 902.47  # 10,000 × 0.09 × 366 / 365


def test_yasal_faiz_for_a_partial_period():
    result = calculate_yasal_faiz(50_000, 24, date(2026, 1, 1), date(2026, 1, 31))
    assert result['days'] == 30
    assert result['interest'] == 986.30  # 50,000 × 0.24 × 30 / 365


def test_yasal_faiz_same_day_is_zero():
    result = calculate_yasal_faiz(10_000, 9, date(2026, 1, 1), date(2026, 1, 1))
    assert (result['days'], result['interest'], result['total']) == (0, 0, 10_000)


def test_yasal_faiz_rejects_an_end_date_before_the_start():
    with pytest.raises(ValueError):
        calculate_yasal_faiz(10_000, 9, date(2026, 2, 1), date(2026, 1, 1))


# --- icra harcı --------------------------------------------------------------

@pytest.mark.parametrize('tutar,rate,expected', [
    (1_000, 4.55, 45.5),
    (123_456.78, 4.55, 5_617.28),
    (0, 4.55, 0),
    (10_000, 0, 0),
])
def test_icra_harci(tutar, rate, expected):
    assert calculate_icra_harci(tutar, rate)['harc'] == expected


# --- API ---------------------------------------------------------------------

@pytest.mark.django_db
def test_vekalet_endpoint_returns_the_result_and_records_the_run(auth_client, user):
    response = auth_client.post(f'{C}/nispi_vekalet_ucreti/', {'dava_degeri': 250_000}, format='json')

    assert response.status_code == 200
    assert response.json()['total_fee'] == 38_500
    run = FeeCalculation.objects.get()
    assert (run.owner, run.calculator_key, run.result['total_fee']) == (user, 'nispi_vekalet_ucreti', 38_500)


@pytest.mark.django_db
def test_vekalet_endpoint_accepts_custom_brackets(auth_client):
    response = auth_client.post(f'{C}/nispi_vekalet_ucreti/', {
        'dava_degeri': 3_000,
        'brackets': [{'upper_bound': 1_000, 'rate_percent': 10}, {'upper_bound': None, 'rate_percent': 5}],
    }, format='json')
    assert response.json()['total_fee'] == 200


@pytest.mark.django_db
def test_faiz_endpoint(auth_client):
    response = auth_client.post(f'{C}/yasal_faiz/', {
        'principal': 10_000, 'annual_rate_percent': 9, 'start_date': '2023-01-01', 'end_date': '2024-01-01',
    }, format='json')
    assert response.status_code == 200
    assert response.json()['total'] == 10_900


@pytest.mark.django_db
def test_harc_endpoint(auth_client):
    response = auth_client.post(f'{C}/icra_harci/', {'tutar': 1_000, 'rate_percent': 4.55}, format='json')
    assert response.json()['harc'] == 45.5


@pytest.mark.django_db
@pytest.mark.parametrize('key,payload', [
    ('nispi_vekalet_ucreti', {}),
    ('nispi_vekalet_ucreti', {'dava_degeri': 'çok'}),
    ('nispi_vekalet_ucreti', {'dava_degeri': None}),
    ('nispi_vekalet_ucreti', {'dava_degeri': 1000, 'brackets': [{'rate': 10}]}),
    ('yasal_faiz', {'principal': 10_000, 'annual_rate_percent': 9, 'start_date': '2026-01-01'}),
    ('yasal_faiz', {'principal': 10_000, 'annual_rate_percent': 9, 'start_date': '01.01.2026',
                    'end_date': '2026-02-01'}),
    ('yasal_faiz', {'principal': 10_000, 'annual_rate_percent': 9, 'start_date': '2026-02-01',
                    'end_date': '2026-01-01'}),
    ('icra_harci', {'tutar': 1_000}),
    ('icra_harci', {'tutar': 'bin', 'rate_percent': 4.55}),
])
def test_calculator_endpoint_rejects_bad_input_without_recording_a_run(auth_client, key, payload):
    response = auth_client.post(f'{C}/{key}/', payload, format='json')
    assert response.status_code == 400
    assert 'detail' in response.json()
    assert not FeeCalculation.objects.exists()


@pytest.mark.django_db
def test_unknown_calculator(auth_client):
    assert auth_client.post(f'{C}/kdv/', {}, format='json').status_code == 404


@pytest.mark.django_db
def test_calculators_are_open_to_visitors(api_client):
    # The public site offers them; see test_productization.py for the rest.
    assert api_client.post(f'{C}/icra_harci/', {'tutar': 1, 'rate_percent': 1}, format='json').status_code == 200
