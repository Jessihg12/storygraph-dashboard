"""
enrich_data.py - Fetches series/award info from Open Library API
No API key needed. Run: py enrich_data.py
"""

import csv, json, time, urllib.request, urllib.parse, os

CACHE_FILE = "enrichment_cache.json"
CSV_FILE   = "storygraph_export.csv"

# Load existing cache
cache = {}
if os.path.exists(CACHE_FILE):
    with open(CACHE_FILE, encoding="utf-8") as f:
        cache = json.load(f)
    enriched = sum(1 for v in cache.values() if v.get("enriched") == True)
    print(f"📦 Cache loaded: {len(cache)} entries, {enriched} with API data.")
    if enriched == 0 and len(cache) > 0:
        print("⚠️  Previous cache empty — clearing and re-fetching.")
        cache = {}
else:
    print("🆕 No cache found — starting fresh.")

# Load books
with open(CSV_FILE, encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

target = [r for r in rows if r["Read Status"] in ("read", "to-read")]
print(f"📚 {len(target)} books to enrich.")
print(f"⏱  Estimated time: ~{len(target) // 120} minutes\n")

HEADERS = {"User-Agent": "StorygraphDashboard/1.0 (personal project)"}

AWARD_KEYWORDS = [
    "hugo award", "nebula award", "booker prize", "pulitzer",
    "national book award", "world fantasy", "locus award",
    "carnegie medal", "newbery", "edgar award", "bram stoker",
    "mythopoeic", "costa book", "orange prize", "women's prize",
    "national book critics", "pen/faulkner", "kirkus prize"
]

SERIES_KEYWORDS = [
    "book 1", "book one", "book 2", "book two", "book 3", "book three",
    "book 4", "book four", "book 5", "book five", "book 6", "book 7",
    "#1", "#2", "#3", "#4", "#5",
    "trilogy", "duology", "quadrilogy", "series", "saga",
    "vol.", "volume 1", "volume 2",
    "part one", "part two", "part three",
    "first novel", "second novel", "third novel",
    "first book", "second book", "third book",
    "installment", "sequel", "prequel",
    "the final book", "the last book", "concludes",
]

# Known popular series — catch ones APIs might miss
KNOWN_SERIES = {
    "the hunger games", "catching fire", "mockingjay",
    "twilight", "new moon", "eclipse", "breaking dawn",
    "harry potter",
    "a court of thorns and roses", "a court of mist and fury",
    "a court of wings and ruin", "a court of frost and starlight",
    "throne of glass", "crown of midnight", "heir of fire",
    "kingdom of the wicked", "kingdom of the cursed",
    "from blood and ash", "a heart so fierce and broken",
    "the cruel prince", "the wicked king", "the queen of nothing",
    "red queen", "glass sword", "king's cage",
    "shadow and bone", "siege and storm", "ruin and rising",
    "six of crows", "crooked kingdom",
    "the way of kings", "words of radiance", "oathbringer",
    "name of the wind", "wise man's fear",
    "outlander", "drums of autumn", "voyager",
    "divergent", "insurgent", "allegiant",
    "the maze runner", "the scorch trials", "the death cure",
    "an ember in the ashes", "a torch against the night",
    "the selection", "the elite", "the one",
    "fourth wing", "iron flame",
    "house of earth and blood", "house of sky and breath",
}

def fetch_openlibrary(isbn):
    url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=details"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
            key = f"ISBN:{isbn}"
            if key in data:
                return data[key].get("details", {})
    except Exception:
        pass
    return None

def fetch_openlibrary_search(title, author):
    q = urllib.parse.quote(f"{title} {author}")
    url = f"https://openlibrary.org/search.json?q={q}&limit=1&fields=title,author_name,subject,series,first_publish_year,number_of_pages_median"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
            if data.get("docs"):
                return data["docs"][0]
    except Exception:
        pass
    return None

fetched = failed = skipped = 0

for i, book in enumerate(target):
    title  = book["Title"].strip()
    author = book["Authors"].strip()
    isbn   = book["ISBN/UID"].strip()
    key    = isbn if isbn and isbn.startswith("978") else f"{title}|{author}"

    if key in cache and cache[key].get("enriched"):
        skipped += 1
        continue

    print(f"[{i+1:3}/{len(target)}] {title[:55]:<55}", end=" ", flush=True)

    details = None
    search  = None

    if isbn and isbn.startswith("978"):
        details = fetch_openlibrary(isbn)
    if not details:
        search = fetch_openlibrary_search(title, author)

    # Extract fields
    series_list  = []
    subjects     = []
    page_count   = None
    publish_year = None
    awards       = []
    is_series    = False

    title_lower = title.lower()

    # Check known series list first
    if title_lower in KNOWN_SERIES:
        is_series = True

    if details:
        series_list  = details.get("series", [])
        subjects     = [str(s) for s in details.get("subjects", [])][:15]
        page_count   = details.get("number_of_pages")
        publish_year = str(details.get("publish_date", ""))[:4]
        desc         = str(details.get("description", "")).lower()
        combined     = (str(series_list) + " " + " ".join(subjects) + " " + desc).lower()
        awards       = [kw.title() for kw in AWARD_KEYWORDS if kw in combined]
        for s in subjects:
            sl = s.lower()
            if ("award winner" in sl or "prize winner" in sl or "medal winner" in sl) and s not in awards:
                awards.append(s)
        if not is_series:
            is_series = len(series_list) > 0 or any(kw in combined for kw in SERIES_KEYWORDS)

    elif search:
        series_list  = search.get("series", [])
        subjects     = search.get("subject", [])[:15]
        page_count   = search.get("number_of_pages_median")
        publish_year = str(search.get("first_publish_year", ""))
        combined     = (str(series_list) + " " + " ".join(subjects)).lower()
        awards       = [kw.title() for kw in AWARD_KEYWORDS if kw in combined]
        for s in subjects:
            sl = s.lower()
            if ("award winner" in sl or "prize winner" in sl or "medal winner" in sl) and s not in awards:
                awards.append(s)
        if not is_series:
            is_series = len(series_list) > 0 or any(kw in combined for kw in SERIES_KEYWORDS)

    found = bool(details or search or is_series)

    cache[key] = {
        "enriched":    found,
        "title":       title,
        "author":      author,
        "status":      book["Read Status"],
        "isbn":        isbn,
        "series":      series_list,
        "subjects":    subjects,
        "page_count":  page_count,
        "publish_year": publish_year,
        "awards":      awards,
        "is_series":   is_series,
    }

    if found:
        flag = "🏆" if awards else ("📚" if is_series else "✅")
        print(flag)
        fetched += 1
    else:
        print("❌")
        failed += 1

    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)

    time.sleep(0.5)

series_found = sum(1 for v in cache.values() if v.get("is_series"))
awards_found = sum(1 for v in cache.values() if v.get("awards"))
print(f"\n✅ Done!")
print(f"   {fetched} fetched  |  {skipped} skipped  |  {failed} not found")
print(f"   {series_found} series books detected")
print(f"   {awards_found} award-linked books detected")
print(f"\nNow run: py generate_dashboard.py")
