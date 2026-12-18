# fetch.py - runs every morning on GitHub, pulls data from other websites,
# and saves it to data.json for the web page to show.
# Uses only Python's built-in tools, so nothing needs to be installed.

import json, os, re, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

FRED_KEY = os.environ["FRED_API_KEY"]   # your free key, stored as a GitHub secret

# ---------------------------------------------------------------
# 1) INTEREST RATES from FRED (Federal Reserve Bank of St. Louis)
#    Each code is a FRED "series ID". Find more at fred.stlouisfed.org
# ---------------------------------------------------------------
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

# ---------------------------------------------------------------
# 2) FLORIDA CRE NEWS - free sites only
#    Only stories from the sites in FREE_SITES are kept.
#    To add a site, add a line: "website.com": "Name to show",
#    To remove one, delete its line.
# ---------------------------------------------------------------
FREE_SITES = {
    "bisnow.com":            "Bisnow",
    "connectcre.com":        "Connect CRE",
    "rebusinessonline.com":  "REBusiness",
    "cpexecutive.com":       "Commercial Property Executive",
    "multihousingnews.com":  "Multi-Housing News",
    "floridayimby.com":      "Florida YIMBY",
    "tbbwmag.com":           "Tampa Bay Business & Wealth",
    "fox13news.com":         "FOX 13 Tampa Bay",
    "wfla.com":              "WFLA",
    "baynews9.com":          "Bay News 9",
    "clickorlando.com":      "News 6 Orlando",
    "local10.com":           "Local 10 Miami",
    "news4jax.com":          "News4JAX",
    "winknews.com":          "WINK News",
    "patch.com":             "Patch",
}

# A story must mention one of these to count as Florida news.
FLORIDA_PLACES = [
    "Florida", "Tampa", "St. Petersburg", "St. Pete", "Clearwater", "Largo", "Brandon",
    "Temple Terrace", "Wesley Chapel", "Lakeland", "Sarasota", "Bradenton", "Venice",
    "Hillsborough", "Pinellas", "Pasco", "Polk", "Manatee", "Orlando", "Kissimmee",
    "Lake Nona", "Winter Park", "Sanford", "Daytona", "Miami", "Doral", "Hialeah",
    "Coral Gables", "Aventura", "Fort Lauderdale", "Broward", "Palm Beach", "Boca Raton",
    "Delray Beach", "Jupiter", "Naples", "Fort Myers", "Cape Coral", "Jacksonville",
    "St. Augustine", "Gainesville", "Ocala", "Tallahassee", "Pensacola", "Destin",
    "Panama City", "Port St. Lucie", "Melbourne", "Palm Bay",
]
PLACE_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in FLORIDA_PLACES) + r")\b")

CRE_WORDS = ('(commercial OR lease OR leased OR office OR retail OR industrial OR warehouse '
             'OR "shopping center" OR multifamily OR apartment OR developer OR "sells for" OR buys)')

def search(site):
    q = f'site:{site} (Florida OR Tampa OR Miami OR Orlando OR Jacksonville) {CRE_WORDS} when:14d'
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    return ET.fromstring(get(url)).iter("item")

stories, seen = [], set()
for site, label in FREE_SITES.items():
    try:
        for it in search(site):
            src = it.find("source")
            src_url = (src.get("url") if src is not None else "") or ""
            if site not in src_url:                       # free sites only
                continue
            title = (it.findtext("title") or "").strip()
            src_name = (src.text or "").strip() if src is not None else ""
            if src_name and title.endswith(" - " + src_name):   # drop " - Source" from the end
                title = title[: -len(" - " + src_name)].strip()
            blurb = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
            place = PLACE_RE.search(title) or PLACE_RE.search(blurb)
            if not place or title.lower() in seen:        # Florida only, no repeats
                continue
            seen.add(title.lower())
            when = parsedate_to_datetime(it.findtext("pubDate"))
            stories.append({"title": title, "url": it.findtext("link"), "source": label,
                            "place": place.group(1), "date": when.isoformat()})
    except Exception as e:
        print("Could not get news from", site, e)

stories.sort(key=lambda s: s["date"], reverse=True)
stories = stories[:25]

# ---------------------------------------------------------------
# 3) SAVE everything for the web page
# ---------------------------------------------------------------
with open("data.json", "w") as f:
    json.dump({"updated": datetime.now(timezone.utc).isoformat(),
               "rates": rates, "news": stories}, f, indent=2)
print(f"Saved {len(rates)} rates and {len(stories)} Florida stories")
