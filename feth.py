# fetch.py - runs every morning on GitHub, pulls data from other websites,
# and saves it to data.json for the web page to show.
# Uses only Python's built-in tools, so nothing needs to be installed.

import json, os, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone

FRED_KEY = os.environ["FRED_API_KEY"]   # your free key, stored as a GitHub secret

# 1) INTEREST RATES from FRED (Federal Reserve Bank of St. Louis)
#    Each code is a FRED "series ID". Find more at fred.stlouisfed.org
RATES = {
    "Fed funds target (upper)": "DFEDTARU",
    "Prime rate":               "DPRIME",
    "SOFR":                     "SOFR",
    "5-year Treasury":          "DGS5",
    "10-year Treasury":         "DGS10",
    "30-year mortgage avg":     "MORTGAGE30US",
}

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (CRE desk)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def fred(series_id):
    url = ("https://api.stlouisfed.org/fred/series/observations?"
           + urllib.parse.urlencode({"series_id": series_id, "api_key": FRED_KEY,
                                     "file_type": "json", "sort_order": "desc", "limit": 40}))
    obs = [o for o in json.loads(get(url))["observations"] if o["value"] != "."]
    latest = obs[0]
    month_ago = next((o for o in obs if (datetime.fromisoformat(latest["date"])
                      - datetime.fromisoformat(o["date"])).days >= 28), None)
    return {"value": float(latest["value"]), "date": latest["date"],
            "monthAgo": float(month_ago["value"]) if month_ago else None}

rates = []
for name, sid in RATES.items():
    try:
        rates.append({"name": name, **fred(sid)})
    except Exception as e:
        print("Could not get", name, e)

# 2) NEWS from Google News RSS feeds (free, no key needed)
SEARCHES = ["Tampa commercial real estate", "Florida commercial real estate",
            "commercial real estate market"]

def news(query, limit=6):
    url = ("https://news.google.com/rss/search?"
           + urllib.parse.urlencode({"q": query + " when:14d", "hl": "en-US",
                                     "gl": "US", "ceid": "US:en"}))
    root = ET.fromstring(get(url))
    items = []
    for it in root.iter("item"):
        items.append({"title": it.findtext("title"), "url": it.findtext("link"),
                      "date": it.findtext("pubDate"),
                      "source": it.findtext("source") or "", "topic": query})
        if len(items) >= limit:
            break
    return items

stories, seen = [], set()
for q in SEARCHES:
    try:
        for s in news(q):
            if s["title"] not in seen:
                seen.add(s["title"]); stories.append(s)
    except Exception as e:
        print("Could not get news for", q, e)

# 3) SAVE everything for the web page
with open("data.json", "w") as f:
    json.dump({"updated": datetime.now(timezone.utc).isoformat(),
               "rates": rates, "news": stories}, f, indent=2)
print(f"Saved {len(rates)} rates and {len(stories)} stories")
