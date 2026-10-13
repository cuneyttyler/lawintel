"""Load test over HTTP: simulated users searching and asking, at once.

Points at a running server and measures what a user would feel: how long a
search takes, how long until a chat answer starts and finishes, and how
many requests fail, at a given number of simultaneous users.

    python scripts/load_test.py --base http://127.0.0.1:5012/api/v1 --users 20 --duration 30

Each simulated user registers its own account, then loops: search (four in
five turns) or ask a chat question (one in five), with a short pause between
turns. Run it against a server using the stand-in model (settings.e2e) to
measure our own code, or against one with a real provider to include the
model's latency, which will cost money.

The server's rate limits and monthly allowances apply; under settings.e2e
the rate limits are effectively off, and --chat-share 0 avoids the allowance.
"""

import argparse
import json
import random
import statistics
import threading
import time
import uuid

import httpx

SEARCHES = [
    'kira', 'kira bedelinin tespiti', 'kiracı kirayı ödemezse ev sahibi ne yapabilir', 'tahliye',
    'işe iade', 'kıdem tazminatı nasıl hesaplanır', 'vergi cezası', '"kira bedeli"', 'ecrimisil', 'nafaka',
]
QUESTIONS = [
    'Kiracı kira bedelini ödemezse ne olur?', 'Kira bedeli nasıl belirlenir?',
    'İşe iade davası hangi sürede açılır?', 'Tahliye için hangi şartlar aranır?',
]


SIGNUPS = threading.Semaphore(4)


class Results:
    def __init__(self):
        self.lock = threading.Lock()
        self.samples: dict[str, list[float]] = {}
        self.errors: dict[str, int] = {}

    def add(self, name: str, seconds: float):
        with self.lock:
            self.samples.setdefault(name, []).append(seconds)

    def error(self, name: str):
        with self.lock:
            self.errors[name] = self.errors.get(name, 0) + 1


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(p * (len(ordered) - 1))))]


def user_loop(base: str, stop: dict, chat_share: float, think: float, results: Results, ready: threading.Barrier):
    name = f'load-{uuid.uuid4().hex[:10]}'
    with httpx.Client(base_url=base, timeout=60) as client:
        # Setting up, not the thing measured: a few at a time, because sixty
        # people do not sign up in the same second and hashing sixty
        # passwords at once would be a test of that instead.
        with SIGNUPS:
            registered = client.post('/auth/register/', json={
                'email': f'{name}@example.com', 'username': name, 'password': 'uzun-ve-guclu-bir-parola',
                'accept_terms': True,
            })
        if registered.status_code != 201:
            results.error(f'register {registered.status_code}')
            ready.abort()
            return
        client.headers['Authorization'] = f'Bearer {registered.json()["access"]}'
        try:
            ready.wait(timeout=600)   # everyone starts the timed part together
        except threading.BrokenBarrierError:
            return

        # stop['at'] is set by the barrier once every user has registered.
        while time.monotonic() < stop['at']:
            if random.random() < chat_share:
                ask(client, results)
            else:
                search(client, results)
            time.sleep(random.uniform(0, think * 2))


def search(client: httpx.Client, results: Results):
    started = time.monotonic()
    try:
        response = client.get('/documents/', params={'q': random.choice(SEARCHES)})
    except httpx.HTTPError as exc:
        results.error(f'search {type(exc).__name__}')
        return
    if response.status_code == 200:
        results.add('search', time.monotonic() - started)
    else:
        results.error(f'search {response.status_code}')


def ask(client: httpx.Client, results: Results):
    try:
        session = client.post('/chat/sessions/', json={})
        if session.status_code != 201:
            results.error(f'chat session {session.status_code}')
            return
        started = time.monotonic()
        first_token = None
        ended = False
        with client.stream('POST', f'/chat/sessions/{session.json()["id"]}/ask_stream/',
                           json={'question': random.choice(QUESTIONS)}) as response:
            if response.status_code != 200:
                results.error(f'chat {response.status_code}')
                return
            for line in response.iter_lines():
                if not line.startswith('data:'):
                    continue
                event = json.loads(line[5:])
                if event['type'] == 'token' and first_token is None:
                    first_token = time.monotonic() - started
                elif event['type'] == 'error':
                    results.error(f'chat answer {event.get("kind")}')
                    return
                elif event['type'] == 'done':
                    ended = True
        if not ended:
            results.error('chat ended without an answer')
            return
        if first_token is not None:
            results.add('chat: first token', first_token)
        results.add('chat: complete', time.monotonic() - started)
    except httpx.HTTPError as exc:
        results.error(f'chat {type(exc).__name__}')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--base', default='http://127.0.0.1:5012/api/v1')
    parser.add_argument('--users', type=int, default=10)
    parser.add_argument('--duration', type=float, default=30, help='seconds of load, after everyone has registered')
    parser.add_argument('--chat-share', type=float, default=0.2, help='fraction of turns that are chat questions')
    parser.add_argument('--think', type=float, default=1.0, help='mean pause between a user\'s turns, seconds')
    args = parser.parse_args()

    results = Results()
    stop = {'at': float('inf')}
    ready = threading.Barrier(args.users, action=lambda: stop.__setitem__('at', time.monotonic() + args.duration))

    def run():
        user_loop(args.base, stop, args.chat_share, args.think, results, ready)

    threads = [threading.Thread(target=run, daemon=True) for _ in range(args.users)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    print(f'\n{args.users} users, {args.duration:.0f} s, {args.chat_share:.0%} chat turns, {args.think:.1f} s mean pause\n')
    if not results.samples:
        print('No request succeeded.')
    for name in sorted(results.samples):
        values = results.samples[name]
        print(f'{name:<22} n={len(values):<5} {len(values) / args.duration:6.1f}/s   '
              f'median {statistics.median(values) * 1000:6.0f} ms   p95 {percentile(values, 0.95) * 1000:6.0f} ms   '
              f'max {max(values) * 1000:6.0f} ms')
    total = sum(len(v) for name, v in results.samples.items() if name != 'chat: first token')
    failed = sum(results.errors.values())
    print(f'\nfailed: {failed} of {total + failed}')
    for name, count in sorted(results.errors.items()):
        print(f'  {name}: {count}')


if __name__ == '__main__':
    main()
