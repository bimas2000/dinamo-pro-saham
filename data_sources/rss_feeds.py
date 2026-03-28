import feedparser
import logging
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

RSS_SOURCES = {
    'cnbc':   'https://www.cnbcindonesia.com/market/rss',
    'bisnis': 'https://www.bisnis.com/rss',
    'google': 'https://news.google.com/rss/search?q=saham+IHSG&hl=id&gl=ID&ceid=ID:id',
}

IDX_NEWS_URL = 'https://www.idx.co.id/id/berita/berita-dan-pengumuman/'


def fetch_feed(name: str, url: str, max_items: int = 5) -> list:
    """Fetch and parse a single RSS feed."""
    try:
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:max_items]:
            items.append({
                'judul': entry.get('title', ''),
                'link':  entry.get('link', ''),
                'waktu': entry.get('published', ''),
                'sumber': name.upper()
            })
        return items
    except Exception as e:
        logger.warning("RSS fetch error [%s]: %s", name, e)
        return []


def fetch_all_news(max_per_source: int = 5) -> list:
    """Fetch from all sources concurrently, merge and deduplicate."""
    all_items = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            executor.submit(fetch_feed, name, url, max_per_source): name
            for name, url in RSS_SOURCES.items()
        }
        for future in futures:
            all_items.extend(future.result())
    # Deduplicate by link
    seen = set()
    unique = []
    for item in all_items:
        if item['link'] not in seen:
            seen.add(item['link'])
            unique.append(item)
    return unique


def fetch_news_emiten(kode: str, max_items: int = 5) -> list:
    """Fetch stock-specific news via Google News RSS."""
    url = f'https://news.google.com/rss/search?q={kode}+saham&hl=id&gl=ID&ceid=ID:id'
    return fetch_feed('google', url, max_items)
