"""Robust Turkish lawyer & law-firm email crawler by city.

Discovers law firms and bar association pages via paginated Bing search +
predictable provincial bar association URLs, crawls contact/team/directory
subpages, decodes `mailto:` and Cloudflare `data-cfemail` obfuscation, and
merges deduplicated emails into docs/search_by_city/<city>.md.

Usage:
    python scripts/crawl_lawyers.py --cities İstanbul Ankara İzmir --max-sites 60
    python scripts/crawl_lawyers.py --all --max-sites 50
"""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import html
from pathlib import Path
import re
from urllib.parse import urljoin, urlparse

import httpx

CITIES = [
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara", "Antalya", "Ardahan",
    "Artvin", "Aydın", "Balıkesir", "Bartın", "Batman", "Bayburt", "Bilecik", "Bingöl", "Bitlis",
    "Bolu", "Burdur", "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Düzce",
    "Edirne", "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane", "Hakkari",
    "Hatay", "Iğdır", "Isparta", "İstanbul", "İzmir", "Kahramanmaraş", "Karabük", "Karaman", "Kars",
    "Kastamonu", "Kayseri", "Kırıkkale", "Kırklareli", "Kırşehir", "Kilis", "Kocaeli", "Konya", "Kütahya",
    "Malatya", "Manisa", "Mardin", "Mersin", "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu",
    "Osmaniye", "Rize", "Sakarya", "Samsun", "Siirt", "Sinop", "Sivas", "Şanlıurfa", "Şırnak",
    "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Uşak", "Van", "Yalova", "Yozgat", "Zonguldak",
]

FOLD = str.maketrans("İIıĞğÜüŞşÖöÇç ", "iiigguussoocc_")
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
MAILTO_RE = re.compile(r'mailto:([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})', re.I)
CFEMAIL_RE = re.compile(r'data-cfemail=["\']([0-9a-fA-F]+)["\']')
HREF_RE = re.compile(r'href=["\']([^"\'#]+)["\']', re.I)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)

IGNORE_DOMAINS = (
    "example.com", "sentry.io", "wixpress.com", "schema.org", "w3.org",
    "duckduckgo.com", "google.com", "bing.com", "microsoft.com", "msn.com",
    "yahoo.com", "yandex.com", "facebook.com", "instagram.com", "linkedin.com",
    "twitter.com", "x.com", "youtube.com", "apple.com", "cloudflare.com",
)
IGNORE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".pdf", ".woff", ".woff2")
SUBPAGE_HINTS = ("iletisim", "contact", "avukat", "ekip", "kadro", "team", "hakkimizda", "about", "levha", "rehber")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}


def slug(city: str) -> str:
    return re.sub(r"[^a-z0-9_]", "", city.translate(FOLD).lower())


def decode_cfemail(hex_str: str) -> str:
    try:
        key = int(hex_str[:2], 16)
        return "".join(chr(int(hex_str[i : i + 2], 16) ^ key) for i in range(2, len(hex_str), 2))
    except ValueError:
        return ""


def is_valid_email(email: str) -> bool:
    em = email.lower().strip()
    if any(em.endswith(ext) for ext in IGNORE_EXTS):
        return False
    domain = em.split("@", 1)[-1]
    if any(bad in domain for bad in IGNORE_DOMAINS):
        return False
    return 5 <= len(em) <= 120


def extract_emails(html_text: str) -> set[str]:
    found: set[str] = set()
    decoded = html.unescape(html_text)
    for raw in MAILTO_RE.findall(decoded):
        if is_valid_email(raw):
            found.add(raw.lower())
    for cf in CFEMAIL_RE.findall(decoded):
        em = decode_cfemail(cf)
        if "@" in em and is_valid_email(em):
            found.add(em.lower())
    for raw in EMAIL_RE.findall(decoded):
        if is_valid_email(raw):
            found.add(raw.lower())
    return found


def search_bing_urls(client: httpx.Client, query: str, pages: int = 3) -> list[str]:
    urls: list[str] = []
    seen_hosts: set[str] = set()
    ck_re = re.compile(r'[?&]u=a1([A-Za-z0-9_-]+)')
    cite_re = re.compile(r'<cite[^>]*>(.*?)</cite>', re.I | re.S)

    def _add(raw_u: str) -> None:
        if not raw_u.startswith("http"):
            raw_u = "https://" + raw_u.lstrip("/")
        parsed = urlparse(raw_u)
        host = parsed.netloc.lower()
        if not host or "." not in host or any(b in host for b in IGNORE_DOMAINS):
            return
        if host not in seen_hosts:
            seen_hosts.add(host)
            urls.append(f"{parsed.scheme}://{parsed.netloc}{parsed.path or '/'}")

    for p in range(pages):
        try:
            r = client.get(
                "https://www.bing.com/search",
                params={"q": query, "first": str(p * 10 + 1)},
                timeout=15,
            )
            if r.status_code != 200:
                break
            for b64 in ck_re.findall(r.text):
                try:
                    padded = b64 + "=" * (-len(b64) % 4)
                    _add(base64.urlsafe_b64decode(padded).decode("utf-8", errors="ignore"))
                except Exception:
                    pass
            for c in cite_re.findall(r.text):
                clean = re.sub(r"<[^>]+>", "", html.unescape(c)).strip().split()[0]
                if clean:
                    _add(clean)
            for raw_u in HREF_RE.findall(r.text):
                if raw_u.startswith("http"):
                    _add(raw_u)
        except httpx.HTTPError:
            break
    return urls


def crawl_site_emails(start_url: str, max_pages: int = 8) -> list[dict]:
    found: list[dict] = []
    parsed = urlparse(start_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    queue = [
        start_url,
        urljoin(base, "/iletisim"),
        urljoin(base, "/contact"),
        urljoin(base, "/hakkimizda"),
        urljoin(base, "/ekibimiz"),
    ]
    visited: set[str] = set()
    seen_emails: set[str] = set()
    page_title = parsed.netloc

    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=10) as client:
        while queue and len(visited) < max_pages:
            target = queue.pop(0)
            if target in visited:
                continue
            visited.add(target)
            try:
                r = client.get(target)
                if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
                    continue
                if target == start_url:
                    m = TITLE_RE.search(r.text)
                    if m:
                        page_title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()[:80] or parsed.netloc
                for em in extract_emails(r.text):
                    if em not in seen_emails:
                        seen_emails.add(em)
                        is_firm = any(w in page_title.lower() for w in ("büro", "buro", "hukuk", "ortak", "baro", "partner", "law"))
                        found.append({
                            "name": page_title.replace("|", "/"),
                            "kind": "Hukuk Bürosu" if is_firm else "Avukat",
                            "email": em,
                            "website": base,
                            "source_url": target,
                        })
                for href in HREF_RE.findall(r.text):
                    if any(href.lower().endswith(ext) for ext in IGNORE_EXTS):
                        continue
                    nxt = urljoin(target, href)
                    np = urlparse(nxt)
                    if np.netloc.lower() == parsed.netloc.lower() and nxt not in visited:
                        if any(h in np.path.lower() for h in SUBPAGE_HINTS):
                            queue.append(nxt)
            except httpx.HTTPError:
                continue
    return found


def load_existing(md_path: Path) -> dict[str, dict]:
    existing: dict[str, dict] = {}
    if not md_path.exists():
        return existing
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("| Ad /") or line.startswith("|---"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) >= 5 and "@" in parts[2]:
            existing[parts[2].lower()] = {
                "name": parts[0],
                "kind": parts[1],
                "email": parts[2].lower(),
                "website": parts[3],
                "source_url": parts[4],
            }
    return existing


def save_city(md_path: Path, city: str, records: dict[str, dict]) -> None:
    lines = [
        f"# {city} — Avukatlar ve Hukuk Büroları",
        "",
        f"Toplam bulunan e-posta: **{len(records)}**",
        "",
        "| Ad / Büro | Tür | E-posta | Web Sitesi | Kaynak |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(records.values(), key=lambda x: x["email"]):
        lines.append(f"| {r['name']} | {r['kind']} | {r['email']} | {r['website']} | {r['source_url']} |")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def crawl_city(city: str, out_dir: Path, max_sites: int, pages_per_query: int) -> int:
    md_path = out_dir / f"{slug(city)}.md"
    records = load_existing(md_path)
    city_ascii = slug(city)
    queries = [
        f"{city} avukat hukuk bürosu iletişim",
        f"{city} site:.av.tr iletişim",
        f"{city} avukatlık ortaklığı info@",
        f"{city} barosu avukat levha iletişim",
    ]
    candidate_urls: list[str] = [f"https://www.{city_ascii}barosu.org.tr/"]
    seen_hosts = {f"www.{city_ascii}barosu.org.tr"}

    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=15) as client:
        for q in queries:
            for u in search_bing_urls(client, q, pages=pages_per_query):
                host = urlparse(u).netloc.lower()
                if host not in seen_hosts:
                    seen_hosts.add(host)
                    candidate_urls.append(u)
                if len(candidate_urls) >= max_sites:
                    break
            if len(candidate_urls) >= max_sites:
                break

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(crawl_site_emails, u) for u in candidate_urls]
        for fut in as_completed(futures):
            for entry in fut.result():
                records.setdefault(entry["email"], entry)

    save_city(md_path, city, records)
    print(f"[{city}] total emails: {len(records)} (from {len(candidate_urls)} sites)")
    return len(records)


def rebuild_readme(out_dir: Path) -> None:
    counts = []
    for city in CITIES:
        sl = slug(city)
        cnt = len(load_existing(out_dir / f"{sl}.md"))
        counts.append((city, sl, cnt))
    lines = [
        "# Türkiye İl Bazlı Avukat ve Hukuk Bürosu E-posta Rehberi",
        "",
        f"Toplam il: **{len(counts)}** | Toplam e-posta: **{sum(c[2] for c in counts)}**",
        "",
        "| İl | Dosya | Bulunan E-posta |",
        "|---|---|---:|",
    ]
    for city, sl, cnt in counts:
        lines.append(f"| {city} | [{sl}.md]({sl}.md) | {cnt} |")
    (out_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cities", nargs="+", help="Specific cities to crawl")
    parser.add_argument("--all", action="store_true", help="Crawl all 81 cities")
    parser.add_argument("--max-sites", type=int, default=80, help="Max sites to crawl per city")
    parser.add_argument("--pages", type=int, default=4, help="Bing search pages per query")
    parser.add_argument("--out-dir", type=Path, default=Path("docs/search_by_city"))
    args = parser.parse_args()

    targets = CITIES if args.all else (args.cities or ["İstanbul", "Ankara", "İzmir"])
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for city in targets:
        crawl_city(city, args.out_dir, args.max_sites, args.pages)
    rebuild_readme(args.out_dir)


if __name__ == "__main__":
    main()
