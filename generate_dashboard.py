import csv
import json
import os
from datetime import datetime
from collections import defaultdict

# ── Load CSV ──────────────────────────────────────────────────────────────────
with open("storygraph_export.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

today = datetime.today()

read_books  = [r for r in rows if r["Read Status"] == "read"]
tbr_books   = [r for r in rows if r["Read Status"] == "to-read"]
dnf_books   = [r for r in rows if r["Read Status"] == "did-not-finish"]

def safe_float(v):
    try: return float(v)
    except: return None

# ── Books per year ─────────────────────────────────────────────────────────────
by_year = defaultdict(list)
for r in read_books:
    if r["Date Added"]:
        by_year[r["Date Added"][:4]].append({"title": r["Title"], "author": r["Authors"], "rating": r["Star Rating"] or "—"})
years_sorted = sorted(by_year.keys())
year_counts  = [len(by_year[y]) for y in years_sorted]

# ── Rating distribution ────────────────────────────────────────────────────────
rating_map = defaultdict(list)
for r in read_books:
    if r["Star Rating"]:
        rating_map[r["Star Rating"]].append({"title": r["Title"], "author": r["Authors"]})
ratings_sorted = sorted(rating_map.keys(), key=lambda x: float(x), reverse=True)
rating_counts  = [len(rating_map[k]) for k in ratings_sorted]
rated = [safe_float(r["Star Rating"]) for r in read_books if r["Star Rating"]]
avg_rating = round(sum(rated) / len(rated), 2) if rated else "—"

# ── Top authors ────────────────────────────────────────────────────────────────
author_read  = defaultdict(list)
author_tbr   = defaultdict(list)
for r in read_books:
    if r["Authors"]:
        author_read[r["Authors"]].append({"title": r["Title"], "rating": r["Star Rating"] or "—"})
for r in tbr_books:
    if r["Authors"]:
        author_tbr[r["Authors"]].append({"title": r["Title"], "added": r["Date Added"]})

top_authors = sorted(author_read.items(), key=lambda x: len(x[1]), reverse=True)[:10]
top_author_names  = [a[0] for a in top_authors]
top_author_counts = [len(a[1]) for a in top_authors]
top_author_avgs   = []
for a, books in top_authors:
    vals = [safe_float(b["rating"]) for b in books if b["rating"] != "—"]
    top_author_avgs.append(round(sum(vals)/len(vals), 2) if vals else None)
author_unread = {a: author_tbr.get(a, []) for a, _ in top_authors}

# ── TBR by year ────────────────────────────────────────────────────────────────
tbr_by_year = defaultdict(list)
for r in tbr_books:
    if r["Date Added"]:
        tbr_by_year[r["Date Added"][:4]].append({"title": r["Title"], "author": r["Authors"], "added": r["Date Added"]})
tbr_years_sorted = sorted(tbr_by_year.keys())
tbr_year_counts  = [len(tbr_by_year[y]) for y in tbr_years_sorted]

# ── TBR age buckets ────────────────────────────────────────────────────────────
age_buckets = {"< 1 year": [], "1-2 years": [], "2-3 years": [], "3-5 years": [], "5+ years": []}
for r in tbr_books:
    if r["Date Added"]:
        try:
            added = datetime.strptime(r["Date Added"], "%Y/%m/%d")
            days  = (today - added).days
            yrs   = days / 365
            book  = {"title": r["Title"], "author": r["Authors"], "added": r["Date Added"], "days": days}
            if yrs < 1:   age_buckets["< 1 year"].append(book)
            elif yrs < 2: age_buckets["1-2 years"].append(book)
            elif yrs < 3: age_buckets["2-3 years"].append(book)
            elif yrs < 5: age_buckets["3-5 years"].append(book)
            else:         age_buckets["5+ years"].append(book)
        except: pass

total_tbr_dated = sum(len(v) for v in age_buckets.values())
total_days = sum(b["days"] for v in age_buckets.values() for b in v)
avg_tbr_days = round(total_days / total_tbr_dated) if total_tbr_dated else 0

# ── Load enrichment cache if available ───────────────────────────────────────
enrichment = {}
if os.path.exists("enrichment_cache.json"):
    with open("enrichment_cache.json", encoding="utf-8") as f:
        enrichment = json.load(f)
    print(f"📦 Loaded enrichment cache: {len(enrichment)} entries")

def get_enrichment(book):
    isbn = book["ISBN/UID"].strip()
    title = book["Title"].strip()
    author = book["Authors"].strip()
    key = isbn if isbn and isbn.startswith("978") else f"{title}|{author}"
    return enrichment.get(key, {})

# Award keywords that appear in Open Library subject strings
AWARD_KEYWORDS = [
    "hugo award", "nebula award", "booker prize", "pulitzer",
    "national book award", "world fantasy", "locus award",
    "carnegie medal", "newbery", "edgar award", "bram stoker",
    "mythopoeic", "costa book", "orange prize", "women's prize",
    "national book critics", "pen/faulkner", "kirkus prize",
]

def detect_awards(entry):
    """Return awards for a cache entry.

    Checks the cached awards list first. If empty, falls back to scanning
    the cached subjects directly — catching both specific keyword matches
    (e.g. 'hugo award') and the generic Open Library pattern where award
    subjects are phrased as '<Name> winner' (e.g. 'Quill Award winner').
    """
    if entry.get("awards"):
        return entry["awards"]
    subjects = entry.get("subjects", [])
    if not subjects:
        return []
    combined = " ".join(subjects).lower()
    found = [kw.title() for kw in AWARD_KEYWORDS if kw in combined]
    for s in subjects:
        sl = s.lower()
        if (
            ("award winner" in sl or "prize winner" in sl or "medal winner" in sl)
            and s not in found
        ):
            found.append(s)
    return found

# Build series stats from enrichment
series_books = []
award_books = []

for r in read_books + tbr_books:
    e = get_enrichment(r)
    if not e:
        continue
    awards = detect_awards(e)
    if awards:
        award_books.append({
            "title": r["Title"],
            "author": r["Authors"],
            "status": r["Read Status"],
            "awards": awards
        })
    if e.get("is_series"):
        series_name = ""
        if e.get("series"):
            series_name = e["series"][0] if isinstance(e["series"], list) and e["series"] else str(e.get("series", ""))
        series_books.append({
            "title": r["Title"],
            "author": r["Authors"],
            "status": r["Read Status"],
            "series_name": series_name,
            "page_count": e.get("page_count", "")
        })

enrichment_loaded = len(enrichment) > 0 and any(v.get("enriched") for v in enrichment.values())
enrichment_count  = sum(1 for v in enrichment.values() if v.get("enriched"))
series_count      = len(series_books)
award_count       = len(award_books)

total_pages_read = 0
for r in read_books:
    e = get_enrichment(r)
    if e:
        total_pages_read += e.get("page_count") or 0

# ── JSON for JS ───────────────────────────────────────────────────────────────
by_year_js       = json.dumps(dict(by_year))
rating_map_js    = json.dumps(dict(rating_map))
author_read_js   = json.dumps({a: b for a, b in top_authors})
author_unread_js = json.dumps(author_unread)
tbr_by_year_js   = json.dumps(dict(tbr_by_year))
age_buckets_js   = json.dumps(age_buckets)
series_books_js  = json.dumps(series_books)
award_books_js   = json.dumps(award_books)

# ── HTML ───────────────────────────────────────────────────────────────────────
html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>My Reading Dashboard</title>
<link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@400;700;900&family=Lato:wght@300;400;700&display=swap" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root {{
  --ink:#1a1008; --paper:#f9f4ec; --cream:#f0e8d8;
  --sienna:#8b4513; --gold:#c8923a; --light:#e8d5b7;
  --muted:#7a6a58; --white:#ffffff;
  --shadow:0 4px 24px rgba(90,50,10,0.10);
}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:'Lato',sans-serif;background:var(--paper);color:var(--ink);min-height:100vh}}
header{{background:var(--sienna);padding:48px 40px 36px;text-align:center;position:relative;overflow:hidden}}
header::before{{content:'';position:absolute;inset:0;background:repeating-linear-gradient(45deg,transparent,transparent 40px,rgba(255,255,255,0.03) 40px,rgba(255,255,255,0.03) 80px)}}
header h1{{font-family:'Playfair Display',serif;font-size:3em;font-weight:900;color:var(--light);letter-spacing:-0.02em;position:relative}}
header p{{color:rgba(232,213,183,0.7);font-size:0.95em;margin-top:8px;font-weight:300;letter-spacing:0.08em;text-transform:uppercase;position:relative}}
.container{{max-width:1200px;margin:0 auto;padding:40px 24px}}
.stats-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:16px;margin-bottom:40px}}
.stat-card{{background:var(--white);border-radius:12px;padding:28px 20px;text-align:center;box-shadow:var(--shadow);border-bottom:4px solid var(--gold);transition:transform 0.2s}}
.stat-card:hover{{transform:translateY(-3px)}}
.stat-number{{font-family:'Playfair Display',serif;font-size:2.6em;font-weight:700;color:var(--sienna);line-height:1}}
.stat-label{{font-size:0.78em;color:var(--muted);margin-top:8px;text-transform:uppercase;letter-spacing:0.06em}}
.section-title{{font-family:'Playfair Display',serif;font-size:1.5em;color:var(--sienna);margin-bottom:24px;padding-bottom:10px;border-bottom:2px solid var(--light)}}
.charts-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:24px;margin-bottom:32px}}
.chart-card{{background:var(--white);border-radius:14px;padding:28px;box-shadow:var(--shadow)}}
.chart-card h2{{font-family:'Playfair Display',serif;font-size:1.05em;color:var(--sienna);margin-bottom:6px}}
.chart-hint{{font-size:0.78em;color:var(--muted);margin-bottom:16px;font-style:italic}}
.table-card{{background:var(--white);border-radius:14px;padding:28px;box-shadow:var(--shadow);margin-bottom:24px}}
table{{width:100%;border-collapse:collapse}}
th{{text-align:left;padding:10px 14px;background:var(--cream);color:var(--sienna);font-size:0.78em;text-transform:uppercase;letter-spacing:0.07em;font-weight:700}}
td{{padding:11px 14px;border-bottom:1px solid var(--cream);font-size:0.92em}}
tr:last-child td{{border-bottom:none}}
tr:hover td{{background:#fdf8f1}}
.stars{{color:var(--gold)}}
.badge{{display:inline-block;padding:2px 10px;border-radius:20px;font-size:0.75em;font-weight:700;background:var(--light);color:var(--sienna)}}
.tbr-age-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin-bottom:32px}}
.age-bucket{{background:var(--white);border-radius:12px;padding:20px;text-align:center;box-shadow:var(--shadow);cursor:pointer;transition:transform 0.2s,box-shadow 0.2s;border-top:3px solid var(--light)}}
.age-bucket:hover{{transform:translateY(-3px);box-shadow:0 8px 30px rgba(90,50,10,0.15);border-top-color:var(--gold)}}
.age-bucket .num{{font-family:'Playfair Display',serif;font-size:2em;color:var(--sienna);font-weight:700}}
.age-bucket .lbl{{font-size:0.78em;color:var(--muted);margin-top:4px;text-transform:uppercase;letter-spacing:0.05em}}
.enrich-card{{background:linear-gradient(135deg,#fff8ee,#fdf0dc);border:1px dashed var(--gold);border-radius:14px;padding:28px;margin-bottom:32px;text-align:center}}
.enrich-card h2{{font-family:'Playfair Display',serif;color:var(--sienna);margin-bottom:10px}}
.enrich-card p{{color:var(--muted);font-size:0.92em;line-height:1.6}}
.enrich-card code{{background:var(--cream);padding:2px 8px;border-radius:4px;font-size:0.88em;color:var(--sienna)}}
.modal-overlay{{display:none;position:fixed;inset:0;background:rgba(26,16,8,0.55);backdrop-filter:blur(3px);z-index:1000;align-items:center;justify-content:center;padding:20px}}
.modal-overlay.active{{display:flex}}
.modal{{background:var(--white);border-radius:18px;padding:36px;max-width:700px;width:100%;max-height:80vh;overflow-y:auto;box-shadow:0 20px 60px rgba(90,50,10,0.25);animation:modalIn 0.25s ease}}
@keyframes modalIn{{from{{opacity:0;transform:scale(0.96) translateY(10px)}}to{{opacity:1;transform:scale(1) translateY(0)}}}}
.modal-header{{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:24px}}
.modal-header h3{{font-family:'Playfair Display',serif;font-size:1.4em;color:var(--sienna);line-height:1.3}}
.modal-close{{background:var(--cream);border:none;border-radius:50%;width:36px;height:36px;font-size:1.1em;cursor:pointer;color:var(--muted);flex-shrink:0;margin-left:16px;transition:background 0.2s}}
.modal-close:hover{{background:var(--light);color:var(--sienna)}}
.modal-book{{display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--cream);font-size:0.9em}}
.modal-book:last-child{{border-bottom:none}}
.modal-book-title{{font-weight:700;color:var(--ink)}}
.modal-book-author{{color:var(--muted);font-size:0.85em;margin-top:2px}}
.modal-book-meta{{color:var(--gold);font-weight:700;flex-shrink:0;margin-left:12px}}
.modal-sub{{font-size:0.8em;color:var(--muted);margin-bottom:16px;font-style:italic}}
.modal-section-label{{font-family:'Playfair Display',serif;font-size:1em;color:var(--sienna);margin:20px 0 10px;padding-top:16px;border-top:1px solid var(--cream)}}
</style>
</head>
<body>
<header>
  <h1>📚 My Reading Dashboard</h1>
  <p>Powered by StoryGraph &middot; {len(rows)} books tracked</p>
</header>
<div class="container">

  <div class="stats-grid">
    <div class="stat-card"><div class="stat-number">{len(read_books)}</div><div class="stat-label">Books Read</div></div>
    <div class="stat-card"><div class="stat-number">{len(tbr_books)}</div><div class="stat-label">On TBR</div></div>
    <div class="stat-card"><div class="stat-number">{avg_rating}</div><div class="stat-label">Avg Rating</div></div>
    <div class="stat-card"><div class="stat-number">{len(dnf_books)}</div><div class="stat-label">Did Not Finish</div></div>
    <div class="stat-card"><div class="stat-number">{round(avg_tbr_days/365,1)}</div><div class="stat-label">Avg TBR Age (yrs)</div></div>
    {"" if not (enrichment_loaded and total_pages_read) else f'<div class="stat-card"><div class="stat-number">{total_pages_read:,}</div><div class="stat-label">Pages Read</div></div>'}
  </div>

  <div class="charts-grid">
    <div class="chart-card">
      <h2>📅 Books Read Per Year</h2>
      <p class="chart-hint">Click a bar to see the books</p>
      <canvas id="yearChart"></canvas>
    </div>
    <div class="chart-card">
      <h2>⭐ Star Rating Distribution</h2>
      <p class="chart-hint">Click a bar to see which books</p>
      <canvas id="ratingChart"></canvas>
    </div>
  </div>

  <div class="charts-grid">
    <div class="chart-card">
      <h2>📚 TBR Added Per Year</h2>
      <p class="chart-hint">Click a bar to see what was added</p>
      <canvas id="tbrChart"></canvas>
    </div>
    <div class="chart-card">
      <h2>✍️ Most Read Authors</h2>
      <p class="chart-hint">Click a bar to see books + unread TBR</p>
      <canvas id="authorChart"></canvas>
    </div>
  </div>

  <h2 class="section-title">⏳ TBR Age — How Long Has It Been Waiting?</h2>
  <div class="tbr-age-grid">
    {"".join(f'<div class="age-bucket" onclick="showAgeBucket(this.dataset.key)" data-key="{k}"><div class="num">{len(v)}</div><div class="lbl">{k}</div></div>' for k,v in age_buckets.items())}
  </div>

  <div class="table-card">
    <h2 class="section-title">✍️ Top Authors — Read &amp; Unread</h2>
    <p class="chart-hint" style="margin-bottom:16px">Click a row to see all books read + unread TBR titles</p>
    <table>
      <thead><tr><th>#</th><th>Author</th><th>Read</th><th>Avg Rating</th><th>Unread on TBR</th></tr></thead>
      <tbody>
        {"".join(f'''<tr style="cursor:pointer" onclick="showAuthor(this.dataset.author)" data-author="{top_authors[i][0].replace('"', '&quot;')}">
          <td>{i+1}</td><td><strong>{top_authors[i][0]}</strong></td>
          <td><span class="badge">{top_author_counts[i]}</span></td>
          <td class="stars">{"★ " + str(top_author_avgs[i]) if top_author_avgs[i] else "—"}</td>
          <td>{len(author_unread.get(top_authors[i][0],[]))} book{"s" if len(author_unread.get(top_authors[i][0],[])) != 1 else ""}</td>
        </tr>''' for i in range(len(top_authors)))}
      </tbody>
    </table>
  </div>

  {"" if not enrichment_loaded else f'''
  <h2 class="section-title">🔮 Series &amp; Award Insights</h2>
  <div class="stats-grid" style="margin-bottom:24px">
    <div class="stat-card"><div class="stat-number">{enrichment_count}</div><div class="stat-label">Books Enriched</div></div>
    <div class="stat-card"><div class="stat-number">{series_count}</div><div class="stat-label">Series Books Found</div></div>
    <div class="stat-card"><div class="stat-number">{award_count}</div><div class="stat-label">Award-Linked Books</div></div>
  </div>

  <div class="charts-grid">
    <div class="chart-card">
      <h2>📚 Series Books Detected</h2>
      <p class="chart-hint">Click a row to see details</p>
      <div id="seriesList" style="max-height:320px;overflow-y:auto"></div>
    </div>
    <div class="chart-card">
      <h2>🏆 Award-Linked Books</h2>
      <p class="chart-hint">Books whose descriptions mention major awards</p>
      <div id="awardsList" style="max-height:320px;overflow-y:auto"></div>
    </div>
  </div>
  '''}

  {"" if enrichment_loaded else '''
  <div class="enrich-card">
    <h2>🔮 Series Info &amp; Award Winners — Run Enrichment First</h2>
    <p>To unlock this section, run the enrichment script in your terminal:<br><br>
    <code>py enrich_data.py</code><br><br>
    This will fetch series and award data from Google Books for all 378 books.
    It takes about 6 minutes and only needs to run once — results are cached locally.</p>
  </div>
  '''}
</div>

<div class="modal-overlay" id="modalOverlay" onclick="if(event.target===this)closeModal()">
  <div class="modal">
    <div class="modal-header">
      <h3 id="modalTitle"></h3>
      <button class="modal-close" onclick="closeModal()">✕</button>
    </div>
    <p class="modal-sub" id="modalSub"></p>
    <div id="modalBody"></div>
  </div>
</div>

<script>
const seriesBooks = {series_books_js};
const awardBooks  = {award_books_js};

// Render series list
const seriesEl = document.getElementById('seriesList');
if (seriesEl) {{
  if (seriesBooks.length === 0) {{
    seriesEl.innerHTML = '<p style="color:#aaa;font-size:0.9em;padding:12px">No series books detected yet.</p>';
  }} else {{
    seriesEl.innerHTML = seriesBooks.map(b => `
      <div class="modal-book">
        <div>
          <div class="modal-book-title">${{b.title}}</div>
          <div class="modal-book-author">${{b.author}}${{b.series_name ? ' · <em>' + b.series_name + '</em>' : ''}}</div>
        </div>
        <div class="modal-book-meta" style="font-size:0.78em;color:#7a6a58">${{b.status === 'read' ? '✅ Read' : '📚 TBR'}}</div>
      </div>`).join('');
  }}
}}

// Render awards list
const awardsEl = document.getElementById('awardsList');
if (awardsEl) {{
  if (awardBooks.length === 0) {{
    awardsEl.innerHTML = '<p style="color:#aaa;font-size:0.9em;padding:12px">No award-linked books detected yet.</p>';
  }} else {{
    awardsEl.innerHTML = awardBooks.map(b => `
      <div class="modal-book">
        <div>
          <div class="modal-book-title">${{b.title}}</div>
          <div class="modal-book-author">${{b.author}}</div>
          <div style="font-size:0.78em;color:var(--gold);margin-top:3px">🏆 ${{b.awards.join(', ')}}</div>
        </div>
        <div class="modal-book-meta" style="font-size:0.78em;color:#7a6a58">${{b.status === 'read' ? '✅ Read' : '📚 TBR'}}</div>
      </div>`).join('');
  }}
}}
const ratingMap    = {rating_map_js};
const authorRead   = {author_read_js};
const authorUnread = {author_unread_js};
const tbrByYear    = {tbr_by_year_js};
const ageBuckets   = {age_buckets_js};

function barChart(id, labels, data, color, onClick) {{
  new Chart(document.getElementById(id), {{
    type: 'bar',
    data: {{ labels, datasets: [{{ data, backgroundColor: color, borderRadius: 6, hoverBackgroundColor: '#8b4513' }}] }},
    options: {{
      responsive: true,
      plugins: {{ legend: {{ display: false }} }},
      scales: {{ y: {{ beginAtZero: true }} }},
      onClick: (e, els) => {{ if (els.length) onClick(labels[els[0].index]); }}
    }}
  }});
}}

barChart('yearChart',   {json.dumps(years_sorted)},       {json.dumps(year_counts)},       '#c8923a', showYear);
barChart('ratingChart', {json.dumps(ratings_sorted)},     {json.dumps(rating_counts)},     '#8b4513', showRating);
barChart('tbrChart',    {json.dumps(tbr_years_sorted)},   {json.dumps(tbr_year_counts)},   '#e8d5b7', showTbrYear);
barChart('authorChart', {json.dumps(top_author_names)},   {json.dumps(top_author_counts)}, '#c8923a', showAuthor);

function openModal(title, sub, html) {{
  document.getElementById('modalTitle').textContent = title;
  document.getElementById('modalSub').textContent   = sub;
  document.getElementById('modalBody').innerHTML    = html;
  document.getElementById('modalOverlay').classList.add('active');
}}
function closeModal() {{ document.getElementById('modalOverlay').classList.remove('active'); }}

function bookRow(b, meta) {{
  return `<div class="modal-book">
    <div><div class="modal-book-title">${{b.title}}</div><div class="modal-book-author">${{b.author||''}}</div></div>
    <div class="modal-book-meta">${{meta(b)}}</div>
  </div>`;
}}

function showYear(year) {{
  const books = byYear[year]||[];
  openModal(`Books Read in ${{year}}`, `${{books.length}} book${{books.length!==1?'s':''}}`,
    books.map(b => bookRow(b, b => b.rating ? '★ '+b.rating : '—')).join(''));
}}

function showRating(rating) {{
  const books = ratingMap[rating]||[];
  openModal(`Rated ${{rating}} ★`, `${{books.length}} book${{books.length!==1?'s':''}}`,
    books.map(b => bookRow(b, ()=>'')).join(''));
}}

function showTbrYear(year) {{
  const books = tbrByYear[year]||[];
  openModal(`TBR Added in ${{year}}`, `${{books.length}} book${{books.length!==1?'s':''}} added`,
    books.map(b => bookRow(b, b => b.added||'')).join(''));
}}

function showAuthor(author) {{
  const read   = authorRead[author]||[];
  const unread = authorUnread[author]||[];
  const readHtml = read.map(b => bookRow(b, b => b.rating ? '★ '+b.rating : '—')).join('');
  const unreadHtml = unread.length
    ? `<div class="modal-section-label">📚 On Your TBR (${{unread.length}} book${{unread.length!==1?'s':''}})</div>`
      + unread.map(b => bookRow(b, b => b.added||'')).join('')
    : `<div class="modal-section-label" style="color:#bbb">No unread books by this author on TBR.</div>`;
  openModal(author, `${{read.length}} book${{read.length!==1?'s':''}} read`, readHtml + unreadHtml);
}}

function showAgeBucket(bucket) {{
  const books = [...(ageBuckets[bucket]||[])].sort((a,b)=>b.days-a.days);
  openModal(`TBR — Waiting ${{bucket}}`, `${{books.length}} book${{books.length!==1?'s':''}} · oldest first`,
    books.map(b=>`<div class="modal-book">
      <div><div class="modal-book-title">${{b.title}}</div><div class="modal-book-author">${{b.author}}</div></div>
      <div class="modal-book-meta" style="font-size:0.8em;color:#7a6a58">${{b.added}}</div>
    </div>`).join(''));
}}
</script>
</body>
</html>"""

with open("dashboard.html", "w", encoding="utf-8") as f:
    f.write(html)

print("✅ Enhanced dashboard generated! Open dashboard.html in your browser.")
