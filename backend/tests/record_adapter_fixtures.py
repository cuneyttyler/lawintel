"""Re-records the real government-site responses that test_adapters.py
replays. Run by hand when a site changes its format:

    ./venv/Scripts/python.exe -m tests.record_adapter_fixtures

Makes about a dozen requests in total: a small search and a document per
source, plus one day's listing where the source can be listed by date. The saved bodies are public court decisions and legislation.
"""

import base64
import json
from pathlib import Path

import httpx

from apps.search.adapters import (
    _USER_AGENT,
    AymAdapter,
    DanistayAdapter,
    EmsalAdapter,
    MevzuatAdapter,
    YargitayAdapter,
)

FIXTURES = Path(__file__).parent / 'fixtures' / 'adapters'
QUERY = 'kira'
DAY = '2024-03-04'
HEADERS = {'User-Agent': _USER_AGENT}


def _save(name: str, body: str) -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / name).write_text(body, encoding='utf-8', newline='\n')
    print(f'saved {name} ({len(body)} chars)')


def main() -> None:
    with httpx.Client(timeout=30, headers=HEADERS) as client:
        # Yargıtay
        r = client.post(f'{YargitayAdapter.BASE_URL}/aramalist',
                        json={'data': {'arananKelime': QUERY, 'pageSize': 2, 'pageNumber': 1}})
        r.raise_for_status()
        _save('yargitay_search.json', r.text)
        doc_id = r.json()['data']['data'][0]['id']
        r = client.get(f'{YargitayAdapter.BASE_URL}/getDokuman', params={'id': doc_id})
        r.raise_for_status()
        _save('yargitay_document.json', r.text)

        # UYAP Emsal — one day's listing (no keyword) and one document
        body = EmsalAdapter()._day_body(DAY, 0, 3)
        r = client.post(f'{EmsalAdapter.BASE_URL}/aramadetaylist', json={'data': body})
        r.raise_for_status()
        _save('emsal_day.json', r.text)
        doc_id = r.json()['data']['data'][0]['id']
        r = client.get(f'{EmsalAdapter.BASE_URL}/getDokuman', params={'id': doc_id})
        r.raise_for_status()
        _save('emsal_document.json', r.text)

        # Yargıtay and Danıştay — one day's listing each, through the detailed search
        r = client.post(f'{YargitayAdapter.BASE_URL}/aramadetaylist',
                        json={'data': YargitayAdapter()._day_body(DAY, 0, 3)})
        r.raise_for_status()
        _save('yargitay_day.json', r.text)

        # mevzuat.gov.tr — one legislation type listed with no search phrase
        r = client.post(f'{MevzuatAdapter.BASE_URL}/anasayfa/MevzuatDatatable',
                        json={'draw': 1, 'start': 0, 'length': 3, 'parameters': {'MevzuatTur': 2}})
        r.raise_for_status()
        _save('mevzuat_norm_type.json', r.text)

        # Danıştay
        r = client.post(f'{DanistayAdapter.BASE_URL}/aramalist',
                        json={'data': {'andKelimeler': [], 'orKelimeler': [f'"{QUERY}"'],
                                       'pageSize': 2, 'pageNumber': 1}})
        r.raise_for_status()
        _save('danistay_search.json', r.text)
        doc_id = r.json()['data']['data'][0]['id']
        r = client.get(f'{DanistayAdapter.BASE_URL}/getDokuman', params={'id': doc_id, 'arananKelime': QUERY},
                       headers={'X-Requested-With': 'XMLHttpRequest'})
        r.raise_for_status()
        _save('danistay_document.html', r.text)

        # mevzuat.gov.tr
        r = client.post(f'{MevzuatAdapter.BASE_URL}/anasayfa/MevzuatDatatable', json={
            'draw': 1, 'start': 0, 'length': 2,
            'parameters': {
                'AranacakIfade': base64.b64encode(QUERY.encode()).decode(), 'AranacakYer': 'Icerik',
                'TamCumle': False, 'MevzuatTur': 0, 'GenelArama': True,
            },
        })
        r.raise_for_status()
        _save('mevzuat_search.json', r.text)
        row = r.json()['data'][0]
        r = client.get(f'{MevzuatAdapter.BASE_URL}/anasayfa/MevzuatFihristDetayIframe', params={
            'MevzuatTur': row['mevzuatTur'], 'MevzuatNo': row['mevzuatNo'], 'MevzuatTertip': row['mevzuatTertip'],
        })
        r.raise_for_status()
        _save('mevzuat_document.html', r.text)

        # Anayasa Mahkemesi — no per-document endpoint is used (see AymAdapter).
        r = client.post(f'{AymAdapter.BASE_URL}/core/public/search', json={'page': 0, 'size': 5})
        r.raise_for_status()
        _save('aym_search.json', json.dumps(r.json(), ensure_ascii=False))


if __name__ == '__main__':
    main()
