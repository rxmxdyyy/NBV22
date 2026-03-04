"""
news_fetcher.py v2.0 — 70+ RSS feeds, concurrent fetch, progress bar.
"""

import feedparser
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import os
import sys

LOOKBACK_HOURS  = 36
FINNHUB_KEY     = os.getenv("FINNHUB_KEY", "")
REQUEST_TIMEOUT = 8
MAX_WORKERS     = 20

RSS_FEEDS = [
    ("Federal Reserve",          "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("Fed - H.15 Rates",         "https://www.federalreserve.gov/feeds/h15.xml"),
    ("BLS (CPI / Jobs)",         "https://www.bls.gov/feed/bls_latest.rss"),
    ("BEA (GDP / PCE)",          "https://apps.bea.gov/rss/rss.xml"),
    ("US Treasury",              "https://home.treasury.gov/system/files/rss/rss.xml"),
    ("CFTC",                     "https://www.cftc.gov/rss/pressreleases.xml"),
    ("SEC News",                 "https://www.sec.gov/rss/news/press.rss"),
    ("White House Briefings",    "https://www.whitehouse.gov/feed/"),
    ("CME Group News",           "https://www.cmegroup.com/rss-feeds/cmegroup-news.xml"),
    ("CME Investor Relations",   "https://www.cmegroup.com/rss-feeds/investor-news.xml"),
    ("NASDAQ Futures Alerts",    "https://www.nasdaqtrader.com/rss.aspx?feed=futurestraderalert"),
    ("NASDAQ General News",      "https://www.nasdaqtrader.com/rss.aspx?feed=generalnews"),
    ("Reuters Business",         "https://feeds.reuters.com/reuters/businessNews"),
    ("Reuters Top News",         "https://feeds.reuters.com/reuters/topNews"),
    ("Reuters Markets",          "https://feeds.reuters.com/reuters/financialsNews"),
    ("Reuters US News",          "https://feeds.reuters.com/Reuters/domesticNews"),
    ("AP Business",              "https://feeds.feedburner.com/associated-press/business-news"),
    ("AP Economy",               "https://feeds.feedburner.com/associated-press/economy"),
    ("Bloomberg Economics",      "https://feeds.bloomberg.com/economics/news.rss"),
    ("Bloomberg Markets",        "https://feeds.bloomberg.com/markets/news.rss"),
    ("Bloomberg Top Stories",    "https://feeds.bloomberg.com/politics/news.rss"),
    ("WSJ Economy",              "https://feeds.a.dj.com/rss/RSSEconomics.xml"),
    ("WSJ Markets",              "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"),
    ("WSJ US Business",          "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml"),
    ("FT Markets",               "https://www.ft.com/markets?format=rss"),
    ("FT Economics",             "https://www.ft.com/economics?format=rss"),
    ("CNBC Economy",             "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("CNBC Top News",            "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("CNBC Futures Now",         "https://www.cnbc.com/id/100000519/device/rss/rss.html"),
    ("CNBC Bonds/Rates",         "https://www.cnbc.com/id/20910887/device/rss/rss.html"),
    ("MarketWatch Top",          "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("MarketWatch Economy",      "https://feeds.content.dowjones.io/public/rss/mw_economy"),
    ("MarketWatch Commodities",  "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("Yahoo Finance",            "https://finance.yahoo.com/news/rssindex"),
    ("Seeking Alpha Markets",    "https://seekingalpha.com/market_currents.xml"),
    ("ZeroHedge",                "https://feeds.feedburner.com/zerohedge/feed"),
    ("Business Insider Markets", "https://markets.businessinsider.com/rss/news"),
    ("The Street",               "https://www.thestreet.com/rss/01_news_and_analysis.xml"),
    ("Motley Fool",              "https://www.fool.com/a/feeds/foolwatch?format=rss"),
    ("Kitco Gold News",          "https://www.kitco.com/rss/kitconews.rss"),
    ("Kitco Market Nuggets",     "https://www.kitco.com/rss/marketnuggets.rss"),
    ("Kitco Gold Commentary",    "https://www.kitco.com/rss/commentary.rss"),
    ("Gold Price News",          "https://goldprice.org/rss/gold-price-news.xml"),
    ("Mining.com",               "https://www.mining.com/feed/"),
    ("Barchart Futures",         "https://www.barchart.com/news/rss"),
    ("FXStreet News",            "https://www.fxstreet.com/rss/news"),
    ("FXStreet Analysis",        "https://www.fxstreet.com/rss/analysis"),
    ("FXStreet Central Banks",   "https://www.fxstreet.com/rss/central-banks"),
    ("ForexCrunch",              "https://www.forexcrunch.com/feed/"),
    ("DailyFX",                  "https://www.dailyfx.com/feeds/all"),
    ("Myfxbook Calendar",        "https://www.myfxbook.com/rss/forex-economic-calendar.xml"),
    ("Investopedia News",        "https://www.investopedia.com/feedbuilder/feed/getfeed?feedName=rss_headline"),
    ("LeapRate",                 "https://www.leaprate.com/feed/"),
    ("Trading Economics",        "https://tradingeconomics.com/rss"),
    ("EconDay",                  "https://www.econday.com/rss.asp"),
    ("Calculated Risk",          "https://calculatedrisk.substack.com/feed"),
    ("Investing.com News",       "https://www.investing.com/rss/news.rss"),
    ("Investing.com Analysis",   "https://www.investing.com/rss/analysis.rss"),
    ("Global Finance",           "https://www.gfmag.com/feed"),
    ("Forexlive",                "https://www.forexlive.com/feed/news"),
    ("FT Alphaville",            "https://www.ft.com/alphaville?format=rss"),
    ("FT US",                    "https://www.ft.com/us?format=rss"),
    ("MarketWatch Bonds",        "https://feeds.content.dowjones.io/public/rss/mw_bonds"),
    ("Barron's Markets",        "https://feeds.barrons.com/barrons_marketpulse"),
    ("The Bond Buyer",           "https://www.bondbuyer.com/feeds/rss"),
    ("Al Jazeera World",         "https://www.aljazeera.com/xml/rss/all.xml"),
    ("Politico Economy",         "https://www.politico.com/rss/economy.xml"),
]


def _bar(done, total, label="", width=36):
    filled = int(width * done / total)
    b = "\u2588" * filled + "\u2591" * (width - filled)
    pct = int(100 * done / total)
    sys.stdout.write(f"\r  [{b}] {pct:3d}%  {label:<26}")
    sys.stdout.flush()

def _parse_date(entry):
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return datetime.now(timezone.utc)

def _fetch_one(source, url, cutoff, lock, seen):
    items = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries:
            title = entry.get("title", "").strip()
            if not title:
                continue
            pub = _parse_date(entry)
            if pub < cutoff:
                continue
            with lock:
                if title in seen:
                    continue
                seen.add(title)
            items.append({
                "title":     title,
                "source":    source,
                "published": pub,
                "link":      entry.get("link", ""),
            })
    except Exception:
        pass
    return items

def fetch_headlines(show_progress=True, lookback_hours=None):
    hours  = lookback_hours if lookback_hours is not None else LOOKBACK_HOURS
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    results, seen, lock = [], set(), threading.Lock()
    total, done, ok, fail = len(RSS_FEEDS), 0, 0, 0
    if show_progress:
        print()
        _bar(0, total, f"Starting ({hours}h window)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(_fetch_one, src, url, cutoff, lock, seen): src
                   for src, url in RSS_FEEDS}
        for future in as_completed(futures):
            src = futures[future]
            done += 1
            try:
                items = future.result()
                results.extend(items)
                ok += 1
            except Exception:
                fail += 1
            if show_progress:
                _bar(done, total, src[:26])
    if show_progress:
        _bar(total, total, "Done!")
        print()
    results.sort(key=lambda x: x["published"], reverse=True)
    print(f"  {ok}/{total} feeds ok  |  {fail} failed  |  {len(results)} headlines ({hours}h)")
    return results

def fetch_economic_calendar():
    return _calendar_finnhub() if FINNHUB_KEY else _calendar_investing()

def _calendar_finnhub():
    events = []
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        url   = (f"https://finnhub.io/api/v1/calendar/economic"
                 f"?from={today}&to={today}&token={FINNHUB_KEY}")
        data  = requests.get(url, timeout=REQUEST_TIMEOUT).json().get("economicCalendar", [])
        for ev in data:
            events.append({"event":    ev.get("event", ""),
                            "actual":   str(ev.get("actual",   "")),
                            "forecast": str(ev.get("estimate", "")),
                            "previous": str(ev.get("prev",     ""))})
        print(f"  [finnhub] {len(events)} events")
    except Exception as e:
        print(f"  [finnhub] error: {e}")
    return events

def _calendar_investing():
    events = []
    try:
        headers = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                                  "Chrome/120.0.0.0 Safari/537.36"),
                   "Accept-Language": "en-US,en;q=0.9"}
        resp = requests.get("https://www.investing.com/economic-calendar/",
                            headers=headers, timeout=REQUEST_TIMEOUT)
        soup = BeautifulSoup(resp.text, "html.parser")
        for row in soup.select("tr.js-event-item"):
            n = row.select_one(".event")
            if not n:
                continue
            def gt(sel):
                el = row.select_one(sel)
                return el.get_text(strip=True) if el else ""
            events.append({"event": n.get_text(strip=True), "actual": gt(".actual"),
                            "forecast": gt(".forecast"), "previous": gt(".prev")})
        print(f"  [investing.com] {len(events)} events")
    except Exception as e:
        print(f"  [investing.com] error: {e}")
    return events