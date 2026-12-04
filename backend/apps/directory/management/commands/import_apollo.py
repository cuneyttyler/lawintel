"""Import lawyers from Apollo.io API (B2B contact data).

Apollo.io provides person records with LinkedIn URLs, emails, phone numbers,
titles and organizations. Search for "avukat" / "hukuk" in Turkey.

Requires env var APOLLO_API_KEY.

Usage:
  python manage.py import_apollo --query avukat --city İstanbul --limit 100
"""

from __future__ import annotations

import os
from typing import Optional

import requests
from django.core.management.base import BaseCommand

from apps.directory.models import LawOffice, Lawyer

APOLLO_SEARCH_URL = 'https://api.apollo.io/v1/mixed_people/search'


class Command(BaseCommand):
    help = 'Import lawyers from Apollo.io API'

    def add_arguments(self, parser):
        parser.add_argument(
            '--query',
            type=str,
            default='avukat hukuk',
            help='Search query (person title/keyword)',
        )
        parser.add_argument(
            '--city',
            type=str,
            default='',
            help='City filter (person_locations)',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=100,
            help='Max records to import',
        )

    def handle(self, *args, **options):
        api_key = os.environ.get('APOLLO_API_KEY')
        if not api_key:
            self.stderr.write('APOLLO_API_KEY env var is required.')
            return

        query = options['query']
        city = options['city']
        limit = options['limit']

        self.stdout.write(f'Searching Apollo.io: query="{query}" city="{city}"...')

        params = {
            'api_key': api_key,
            'q_person_title': query,
            'person_titles[]': ['Lawyer', 'Attorney', 'Legal Counsel', 'Avukat', 'Hukuk Danışmanı'],
            'person_locations[]': [city] if city else [],
            'page': 1,
            'per_page': min(limit, 100),
        }

        try:
            resp = requests.get(APOLLO_SEARCH_URL, params=params, timeout=30)
            if resp.status_code != 200:
                self.stderr.write(f'API error {resp.status_code}: {resp.text[:300]}')
                return
            data = resp.json()
        except Exception as exc:
            self.stderr.write(f'Request failed: {exc}')
            return

        people = data.get('people', [])
        total_inserted = 0
        total_skipped = 0

        for person in people:
            if limit and total_inserted >= limit:
                break

            name = person.get('name', '')
            email = person.get('email', '')
            linkedin = person.get('linkedin_url', '')
            city_v = person.get('city', '')
            state = person.get('state', '')
            country = person.get('country', '')
            organization = person.get('organization', {})
            org_name = organization.get('name', '') if isinstance(organization, dict) else ''
            website = organization.get('website_url', '') if isinstance(organization, dict) else ''
            phone_numbers = person.get('phone_numbers', [])
            phone = phone_numbers[0].get('number', '') if phone_numbers else ''
            raw_city = city_v or city or ''

            # Find or create office
            office = None
            if org_name:
                office, _ = LawOffice.objects.get_or_create(
                    name=org_name,
                    city=raw_city,
                    source_type=LawOffice.SourceType.APOLLO,
                    defaults={
                        'office_type': LawOffice.OfficeType.LAW_OFFICE,
                        'email': email,
                        'phone': phone,
                        'website': website,
                        'source_url': website or '',
                        'district': '',
                        'address': '',
                        'specialization': person.get('title', '') or '',
                        'bar_number': '',
                        'is_verified': False,
                    },
                )

            ext_id = person.get('id', '')
            lawyer_ext_id = f'apollo:{ext_id}'

            from apps.directory.models import Lawyer as LawyerModel

            _, created = LawyerModel.objects.update_or_create(
                name=name,
                city=raw_city,
                source_type=LawyerModel.SourceType.APOLLO,
                defaults={
                    'office': office,
                    'email': email,
                    'phone': phone,
                    'linkedin_url': linkedin,
                    'source_url': f'https://app.apollo.io/#/people/{ext_id}' if ext_id else '',
                    'district': '',
                    'address': '',
                    'specialization': person.get('title', '') or '',
                    'bar_number': '',
                    'is_verified': False,
                },
            )
            if created:
                total_inserted += 1
            else:
                total_skipped += 1

        self.stdout.write(
            self.style.SUCCESS(f'Inserted {total_inserted}, skipped {total_skipped}')
        )
