"""Import law offices from Google Places API (New).

Strategy: search each Turkish city/ilçe centroid for "hukuk bürosu",
"avukat", "avukatlık ortaklığı" keywords. Results are de-duplicated by
(name, city, source_type).

Requires env var GOOGLE_PLACES_API_KEY.

Usage:
  python manage.py import_google_places --city İstanbul --limit 50
  python manage.py import_google_places --all-cities --limit 200
"""

from __future__ import annotations

import os
import time

import requests
from django.core.management.base import BaseCommand

from apps.directory.models import LawOffice

# ~81 Turkish city centroids (lat, lng). A handful of major ones; add more
# as needed. These are rough center points — good enough for Places API
# radius search.
CITY_CENTROIDS = {
    'Adana': (37.0000, 35.3213),
    'Adıyaman': (37.7644, 38.2763),
    'Afyonkarahisar': (38.7568, 30.5556),
    'Ağrı': (39.7194, 43.0531),
    'Amasya': (40.6541, 35.8333),
    'Ankara': (39.9334, 32.8597),
    'Antalya': (36.8969, 30.7133),
    'Artvin': (41.1816, 41.8185),
    'Aydın': (37.8445, 27.8439),
    'Balıkesir': (39.6487, 27.8822),
    'Bilecik': (40.1414, 29.9783),
    'Bingöl': (38.8855, 40.4999),
    'Bitlis': (38.3943, 42.1242),
    'Bolu': (40.7357, 31.6077),
    'Burdur': (37.7203, 30.1808),
    'Bursa': (40.1827, 29.0627),
    'Çanakkale': (40.1455, 26.4124),
    'Çankırı': (40.5997, 33.6142),
    'Çorum': (40.5477, 34.9541),
    'Denizli': (37.7742, 29.0875),
    'Diyarbakır': (37.9128, 40.2266),
    'Edirne': (41.6755, 26.5586),
    'Elazığ': (38.6731, 39.2219),
    'Erzincan': (39.7494, 39.5051),
    'Erzurum': (39.9048, 41.2681),
    'Eskişehir': (39.7667, 30.5256),
    'Gaziantep': (37.0593, 37.3827),
    'Giresun': (40.9116, 38.3882),
    'Gümüşhane': (40.4594, 39.4798),
    'Hakkâri': (37.5744, 43.7399),
    'Hatay': (36.4021, 36.3460),
    'Isparta': (37.7635, 30.5473),
    'Mersin': (36.7950, 34.6180),
    'İstanbul': (41.0082, 28.9784),
    'İzmir': (38.4192, 27.1287),
    'Kars': (40.6012, 43.0949),
    'Kastamonu': (41.3813, 33.7823),
    'Kayseri': (38.7231, 35.4856),
    'Kırklareli': (41.7350, 27.2226),
    'Kırşehir': (39.1457, 34.1625),
    'Kocaeli': (40.7769, 29.9249),
    'Konya': (37.8673, 32.4831),
    'Kütahya': (39.4175, 29.9828),
    'Malatya': (38.3552, 38.3095),
    'Manisa': (38.6181, 27.4289),
    'Kahramanmaraş': (37.5826, 36.9296),
    'Mardin': (37.3151, 40.7399),
    'Muğla': (37.2161, 28.3642),
    'Muş': (38.7421, 41.5044),
    'Nevşehir': (38.6241, 34.7221),
    'Niğde': (37.9696, 34.6825),
    'Ordu': (40.9837, 37.8781),
    'Rize': (41.0202, 40.5214),
    'Sakarya': (40.7666, 30.3952),
    'Samsun': (41.2828, 36.3301),
    'Siirt': (37.9324, 41.9455),
    'Sinop': (42.0231, 35.1528),
    'Sivas': (39.7482, 37.0143),
    'Tekirdağ': (40.9759, 27.5095),
    'Tokat': (40.3187, 36.5521),
    'Trabzon': (41.0015, 39.7169),
    'Tunceli': (39.1078, 39.5318),
    'Şanlıurfa': (37.1573, 38.7849),
    'Uşak': (38.6751, 29.4015),
    'Van': (38.4924, 43.3822),
    'Yozgat': (39.8185, 34.8155),
    'Zonguldak': (41.4542, 31.7872),
    'Aksaray': (38.3671, 34.0339),
    'Bayburt': (40.2548, 40.2236),
    'Karaman': (37.1811, 33.2154),
    'Kırıkkale': (39.8458, 33.5125),
    'Batman': (37.8812, 41.1352),
    'Şırnak': (37.5119, 42.4616),
    'Bartın': (41.6256, 32.3329),
    'Ardahan': (41.1109, 42.7024),
    'Iğdır': (39.9167, 44.0333),
    'Yalova': (40.6552, 29.2677),
    'Karabük': (41.1999, 32.6181),
    'Kilis': (36.7167, 37.1167),
    'Osmaniye': (37.0735, 36.2530),
    'Düzce': (40.8436, 31.1546),
}

# Keywords to try per city
KEYWORDS = ['hukuk bürosu', 'avukat', 'avukatlık ortaklığı', 'hukuk danışmanlığı']

PLACES_TEXT_SEARCH_URL = 'https://places.googleapis.com/v1/places:searchText'


class Command(BaseCommand):
    help = 'Import law offices from Google Places API'

    def add_arguments(self, parser):
        parser.add_argument(
            '--city',
            type=str,
            default='',
            help='City name to search (must match CITY_CENTROIDS key exactly)',
        )
        parser.add_argument(
            '--all-cities',
            action='store_true',
            default=False,
            help='Search all cities in CITY_CENTROIDS',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=60,
            help='Max results per city per keyword',
        )

    def handle(self, *args, **options):
        api_key = os.environ.get('GOOGLE_PLACES_API_KEY')
        if not api_key:
            self.stderr.write('GOOGLE_PLACES_API_KEY env var is required.')
            return

        limit = options['limit']
        cities = list(CITY_CENTROIDS.keys()) if options['all_cities'] else [options['city']]
        if not cities or options['city'] not in CITY_CENTROIDS and not options['all_cities']:
            self.stderr.write('Specify --city <name> or --all-cities.')
            self.stdout.write('Available cities: ' + ', '.join(sorted(CITY_CENTROIDS)))
            return

        total_inserted = 0
        for city in cities:
            lat, lng = CITY_CENTROIDS[city]
            self.stdout.write(f'Searching {city} ({lat}, {lng})...')
            for kw in KEYWORDS:
                inserted = self._search_city(api_key, kw, city, lat, lng, limit)
                total_inserted += inserted
                time.sleep(0.2)  # be polite to the API
            self.stdout.write(f'  {city}: inserted {inserted} new offices')

        self.stdout.write(self.style.SUCCESS(f'Total inserted: {total_inserted}'))

    def _search_city(self, api_key, keyword, city, lat, lng, limit):
        headers = {
            'Content-Type': 'application/json',
            'X-Goog-Api-Key': api_key,
            'X-Goog-FieldMask': 'places.displayName,places.formattedAddress,places.phoneNumber,places.websiteUri,places.location,places.rating,places.types,places.id',
        }
        body = {
            'textQuery': f'{keyword} {city} Türkiye',
            'locationBias': {
                'circle': {
                    'center': {'latitude': lat, 'longitude': lng},
                    'radius': 20000.0,  # 20 km
                }
            },
            'pageSize': min(limit, 20),
            'languageCode': 'tr',
        }

        try:
            resp = requests.post(PLACES_TEXT_SEARCH_URL, headers=headers, json=body, timeout=20)
            if resp.status_code != 200:
                self.stderr.write(f'  API error {resp.status_code}: {resp.text[:200]}')
                return 0
            data = resp.json()
        except Exception as exc:
            self.stderr.write(f'  Request failed: {exc}')
            return 0

        places = data.get('places', [])
        inserted = 0
        for p in places:
            display = p.get('displayName', {})
            name = display.get('text', '') if isinstance(display, dict) else str(display)
            addr = p.get('formattedAddress', '')
            phone = p.get('phoneNumber', '')
            website = p.get('websiteUri', '')
            loc = p.get('location', {})
            lat_v = loc.get('latitude')
            lng_v = loc.get('longitude')

            # Parse district from address (Turkish addresses often end with district, city)
            district = ''
            parts = [p_.strip() for p_ in addr.split(',') if p_.strip()]
            if len(parts) >= 2:
                district = parts[-2]

            obj, created = LawOffice.objects.update_or_create(
                name=name,
                city=city,
                source_type=LawOffice.SourceType.GOOGLE_PLACES,
                defaults={
                    'office_type': LawOffice.OfficeType.LAW_OFFICE,
                    'email': '',
                    'phone': phone,
                    'website': website,
                    'source_url': website or '',
                    'district': district,
                    'address': addr,
                    'latitude': lat_v,
                    'longitude': lng_v,
                    'specialization': '',
                    'bar_number': '',
                    'is_verified': False,
                },
            )
            if created:
                inserted += 1

        return inserted
