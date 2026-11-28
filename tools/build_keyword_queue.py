"""Build tools/keywords.json (the posting queue) for tilaaiptv.com from a Semrush export.

Usage: python tools/build_keyword_queue.py <export.xlsx> [--exclude other-site-tracking.json ...]

Rules (the user's standing keyword policy, see tools/keyword_policy.json):
  - commercial / support intent only: NO free, m3u, playlist, reddit, apk, kodi, reviews/kokemuksia, legality, "iptv box", codes, forums
  - allowlist: every word of a kept keyword must be a generic Finnish/English word or a device/app category,
    so other sellers' and apps' brand names are dropped even when we have never seen them
  - skip keywords already owned by a page, near-duplicates (same word set after folding synonyms/years),
    and every keyword the sister site suomiiptv.tv already has (published or queued): pass its tracking file with --exclude
  - language per keyword: Finnish words -> "fi", otherwise "en"
  - order: low difficulty first (KD <= 40), then volume
"""
import json, os, re, sys, unicodedata
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = json.load(open(os.path.join(ROOT, "tools", "keyword_policy.json"), encoding="utf-8"))
DENY = re.compile(POLICY["deny_regex"], re.I)
DENY_EXTRA = re.compile(r"crack|keygen|hack|warez|cccam|oscam|xtream|codes?|koodi\w*|login|activation|upload|editor|github|torrent|vpn|apk|"
                        r"\b(download|lataa|url|urls|link|links|linkki\w*|list|lists|lista\w*|source|server|client|software|plugin|protocol|web|vlan|"
                        r"player|players|pro|simple|lifetime|instant|unlimited|trial|kokeilu\w*|premier|league|"
                        r"adult|adults|porn|porno|xxx|sex|aikuis\w*|lailli\w*|laiton|laittom\w*|legal\w*|illegal|arvio\w*|kokemus|nordic)\b|smart iptv|net iptv|set iptv", re.I)

FI_WORDS = set("""suomi suomen suomessa suomeksi suomalainen suomalaiset suomalaisia tilaa tilaus tilata osta ostaa halpa halvin halvat halpaa
paras parhaat parempi hinta hinnat hintaan palvelu palvelut palveluntarjoaja palveluntarjoajat tarjoaja tarjoajat kanava kanavat kanavia
sovellus sovellukset asennus asentaa asennusohje ohje ohjeet toimii ei televisio telkkari urheilu jalkapallo jääkiekko
katso katsoa katsominen netti-tv netissä nettitelevisio kuukausi kuukausimaksu vuosi tilausmaksu älytv älytelevisio laatu kanavapaketti
paketti paketit liittymä yhteys nopeus ongelma ongelmat pätkii""".split())
ALLOW = FI_WORDS | set("""
iptv tv best top cheap cheapest buy price prices cost subscription subscriptions provider providers service services supplier suppliers
channel channels sport sports football hockey live stream streaming online watch finland finnish scandinavia scandinavian europe
how to on for in with and of the is does work works working not ja kanssa
setup install guide test epg hd 4k uhd app apps application smart internet router wifi buffering
android windows mac macbook pc chromecast apple iphone ipad ios samsung lg sony philips xiaomi tcl hisense nvidia shield
firestick fire stick mag vlc chrome chromebook linux google digital home
""".split())

SAME = {"parhaat": "best", "paras": "best", "parempi": "best", "top": "best", "halpa": "cheap", "halvin": "cheap", "halvat": "cheap",
        "halpaa": "cheap", "cheapest": "cheap", "osta": "buy", "ostaa": "buy", "tilaa": "buy", "tilata": "buy",
        "prices": "price", "hinta": "price", "hinnat": "price", "hintaan": "price", "cost": "price",
        "providers": "provider", "service": "provider", "services": "provider", "supplier": "provider", "suppliers": "provider",
        "palvelu": "provider", "palvelut": "provider", "palveluntarjoaja": "provider", "palveluntarjoajat": "provider",
        "tarjoaja": "provider", "tarjoajat": "provider",
        "channels": "channel", "kanavat": "channel", "kanava": "channel", "kanavia": "channel",
        "subscriptions": "subscription", "tilaus": "subscription",
        "suomi": "finland", "suomen": "finland", "suomessa": "finland", "suomalainen": "finland", "suomalaiset": "finland",
        "suomalaisia": "finland", "finnish": "finland", "suomeksi": "finland",
        "apps": "app", "application": "app", "sovellus": "app", "sovellukset": "app",
        "working": "work", "works": "work", "does": "work", "toimii": "work",
        "install": "setup", "asennus": "setup", "asentaa": "setup", "asennusohje": "setup",
        "football": "jalkapallo", "ohje": "guide", "ohjeet": "guide", "televisio": "tv", "telkkari": "tv"}
FILLER = {"i", "for", "on", "in", "with", "and", "of", "the", "is", "to", "how", "ja", "kanssa", "not", "ei"}


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def core(kw):
    words = slugify(kw).replace("ip-tv", "iptv").split("-")
    c = frozenset(SAME.get(w, w) for w in words if w and w not in FILLER and not re.fullmatch(r"\d{1,2}|20\d\d", w))
    # one article per device/topic: "iptv ipad", "iptv app ipad" and "best iptv app for ipad" are the same search
    return c


def topic(c):
    t = frozenset(TOPIC.get(w, w) for w in c) - GENERIC
    return t or c


TOPIC = {"mac": "macbook", "stream": "streaming", "live": "streaming", "online": "streaming", "watch": "streaming",
         "sports": "sport", "urheilu": "sport", "jalkapallo": "sport", "chromecast": "google", "europe": "scandinavia",
         "scandinavian": "scandinavia"}
GENERIC = {"iptv", "app", "best", "smart", "tv", "subscription", "channel", "internet", "provider"}


def owned():
    """keywords already owned by a page or post (focus keyword in the front-matter) plus the main keyword and the policy's secondaries"""
    out = {POLICY["main"], *POLICY["secondary"]}
    for kind in ("pages", "posts"):
        for lang in ("en", "fi"):
            d = os.path.join(ROOT, "tools", kind, lang)
            if not os.path.isdir(d):
                continue
            for fn in os.listdir(d):
                raw = open(os.path.join(d, fn), encoding="utf-8").read()
                m = re.match(r"\s*<!--(\{.*?\})-->", raw, re.S)
                if m and json.loads(m.group(1)).get("keyword"):
                    out.add(json.loads(m.group(1))["keyword"])
    return out


def excluded(paths):
    """keywords another site already targets (published or queued): tracking json with a 'keywords' list, or a plain list"""
    out = set()
    for p in paths:
        d = json.load(open(p, encoding="utf-8"))
        items = d["keywords"] if isinstance(d, dict) else d
        out |= {str(k["keyword"] if isinstance(k, dict) else k).lower() for k in items}
    return out


def main(export, exclude):
    rows = list(openpyxl.load_workbook(export, read_only=True).active.iter_rows(values_only=True))[1:]
    ex = excluded(exclude)
    seen_core = {core(k) for k in owned()} | {core(k) for k in ex}
    seen_topic = {topic(core(k)) for k in owned()}
    kept, dropped = [], {"deny": 0, "allowlist": 0, "owned/dup/sister": 0, "volume": 0}
    for kw, intent, vol, kd, *_ in rows:
        if not kw:
            continue
        kw = str(kw).strip().lower()
        vol, kd = int(vol or 0), int(kd or 0)
        if vol < 10:
            dropped["volume"] += 1; continue
        if DENY.search(kw) or DENY_EXTRA.search(kw):
            dropped["deny"] += 1; continue
        words = re.split(r"\s+", kw)
        if any(w not in ALLOW for w in words) or not any("tv" in w for w in words):
            dropped["allowlist"] += 1; continue
        c = core(kw)
        if kw in ex or c in seen_core or topic(c) in seen_topic or len(c) < 2:
            dropped["owned/dup/sister"] += 1; continue
        seen_core.add(c); seen_topic.add(topic(c))
        lang = "fi" if any(w in FI_WORDS for w in words) else "en"
        kept.append({"keyword": kw, "slug": slugify(kw), "volume": vol, "kd": kd, "intent": intent, "lang": lang})
    kept.sort(key=lambda r: (r["kd"] > 40, -r["volume"], r["kd"]))
    json.dump(kept, open(os.path.join(ROOT, "tools", "keywords.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(rows)} rows -> {len(kept)} queued ({sum(r['lang'] == 'fi' for r in kept)} fi, "
          f"{sum(r['lang'] == 'en' for r in kept)} en); dropped {dropped}")
    for r in kept[:80]:
        print(f"  {r['lang']} {r['keyword']:<42} vol {r['volume']:>5} kd {r['kd']:>2}")


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0], [args[i + 1] for i, a in enumerate(args) if a == "--exclude"])
