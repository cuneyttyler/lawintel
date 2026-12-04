"""Import lawyers from Proxycurl / Bright Data LinkedIn API.

Proxycurl person/profile endpoint returns LinkedIn profile data including
current company, headline, location, etc. Search requires a LinkedIn URL
or can be combined with their person search API.

Requires env var PROXYCURL_API_KEY.

Usage:
  python manage.py import_proxycurl --linkedin-url https://linkedin.com/in/...
  python manage.py import_proxycurl --search avukat İstanbul --limit 50
"""

from __future__ import annotations

import os

import requests
from django.core.management.base import BaseCommand

from apps.directory.models import LawOffice, Lawyer

PROXYCURL_PERSON_URL = 'https://nubela.co/proxycurl/api/v2/linkedin'


class Command(BaseCommand):
    help = 'Import lawyer profiles from Proxycurl / Bright Data LinkedIn API'

    def add_arguments(self, parser):
        parser.add_argument(
            '--linkedin-url',
            type=str,
            default='',
            help='Single LinkedIn profile URL to enrich',
        )
        parser.add_argument(
            '--search',
            type=str,
            default='',
            help='Search query e.g. "avukat İstanbul"',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=50,
            help='Max records for search mode',
        )

    def handle(self, *args, **options):
        api_key = os.environ.get('PROXYCURL_API_KEY')
        if not api_key:
            self.stderr.write('PROXYCURL_API_KEY env var is required.')
            return

        linkedin_url = options['linkedin_url']
        search_query = options['search']
        limit = options['limit']

        if linkedin_url:
            self._import_single(api_key, linkedin_url)
        elif search_query:
            self._import_search(api_key, search_query, limit)
        else:
            self.stderr.write('Provide --linkedin-url or --search.')

    def _import_single(self, api_key, linkedin_url):
        headers = {'Authorization': f'Bearer {api_key}'}
        params = {'url': linkedin_url, 'skills': 'true', 'personal_emails': 'true'}
        try:
            resp = requests.get(PROXYCURL_PERSON_URL, headers=headers, params=params, timeout=30)
            if resp.status_code != 200:
                self.stderr.write(f'API error {resp.status_code}: {resp.text[:300]}')
                return
            data = resp.json()
        except Exception as exc:
            self.stderr.write(f'Request failed: {exc}')
            return

        self._upsert_from_profile(data)

    def _import_search(self, api_key, search_query, limit):
        # Proxycurl doesn't have a free-text person search in the base API;
        # this uses the person/search endpoint if available on the plan.
        search_url = 'https://nubela.co/proxycurl/api/v2/search/linkedin/person'
        headers = {'Authorization': f'Bearer {api_key}'}
        params = {'keyword': search_query, 'country': 'TR', 'page_size': min(limit, 100)}
        try:
            resp = requests.get(search_url, headers=headers, params=params, timeout=30)
            if resp.status_code != 200:
                self.stderr.write(f'Search API error {resp.status_code}: {resp.text[:300]}')
                return
            data = resp.json()
        except Exception as exc:
            self.stderr.write(f'Search request failed: {exc}')
            return

        results = data.get('results', []) or data.get('people', [])
        inserted = 0
        for item in results:
            if limit and inserted >= limit:
                break
            linkedin = item.get('profile_url') or item.get('linkedin_url', '')
            if linkedin:
                self._import_single(api_key, linkedin)
                inserted += 1

        self.stdout.write(self.style.SUCCESS(f'Imported {inserted} profiles'))

    def _upsert_from_profile(self, data):
        full_name = data.get('full_name', '')
        first = data.get('first_name', '')
        last = data.get('last_name', '')
        name = full_name or f'{first} {last}'.strip()
        company = data.get('company', '')
        headline = data.get('headline', '')  # e.g. "Avukat at X Bürosu"
        city = data.get('city', '') or ''
        country = data.get('country', '') or ''
        if country and country.lower() != 'turkey' and country.lower() != 'türkiye':
            self.stdout.write(f'Skipping non-TR profile: {name} ({country})')
            return
        linkedin = data.get('linkedin_url', '')
        email = ''
        emails = data.get('personal_emails', [])
        if emails:
            email = emails[0]
        phone_numbers = data.get('phone_numbers', [])
        phone = phone_numbers[0] if phone_numbers else ''

        office = None
        if company:
            office, _ = LawOffice.objects.get_or_create(
                name=company,
                city=city,
                source_type=LawOffice.SourceType.PROXYCURL,
                defaults={
                    'office_type': LawOffice.OfficeType.LAW_OFFICE,
                    'email': email,
                    'phone': phone,
                    'website': '',
                    'source_url': linkedin,
                    'district': '',
                    'address': '',
                    'specialization': headline,
                    'bar_number': '',
                    'is_verified': False,
                },
            )

        ext_id = data.get('public_identifier', '') or linkedin.split('/')[-1]
        lawyer_ext_id = f'proxycurl:{ext_id}'

        _, created = Lawyer.objects.update_or_create(
            name=name,
            city=city,
            source_type=Lawyer.SourceType.PROXYCURL,
            defaults={
                'office': office,
                'email': email,
                'phone': phone,
                'linkedin_url': linkedin,
                'source_url': linkedin,
                'district': '',
                'address': '',
                'specialization': headline,
                'bar_number': '',
                'is_verified': False,
            },
        )
        if created:
            self.stdout.write(f'  Imported lawyer: {name} ({city})')
        else:
            self.stdout.write(f'  Skipped (exists): {name} ({city})')
