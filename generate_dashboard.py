import sqlite3
import json

conn = sqlite3.connect("storygraph.db")
cursor = conn.cursor()

# --- Query 1: Books read per year ---
cursor.execute("""
    SELECT 
        SUBSTR(date_added, 1, 4) as year,
        COUNT(*) as total
    FROM books
    WHERE read_status = 'read' AND date_added != ''
    GROUP BY year
    ORDER BY year
""")
books_per_year = cursor.fetchall()

# --- Query 2: Star rating distribution ---
cursor.execute("""
    SELECT 
        star_rating,
        COUNT(*) as count
    FROM books
    WHERE read_status = 'read' AND star_rating IS NOT NULL
    GROUP BY star_rating
    ORDER BY star_rating DESC
""")
rating_dist = cursor.fetchall()

# --- Query 3: Average rating ---
cursor.execute("""
    SELECT ROUND(AVG(star_rating), 2)
    FROM books
    WHERE read_status = 'read' AND star_rating IS NOT NULL
""")
avg_rating = cursor.fetchone()[0]

# --- Query 4: Favorite authors (most read) ---
cursor.execute("""
    SELECT 
        author,
        COUNT(*) as books_read,
        ROUND(AVG(star_rating), 2) as avg_rating
    FROM books
    WHERE read_status = 'read' AND author != ''
    GROUP BY author
    ORDER BY books_read DESC
    LIMIT 10
""")
top_authors = cursor.fetchall()

# --- Query 5: TBR stats ---
cursor.execute("""
    SELECT COUNT(*) FROM books WHERE read_status = 'to-read'
""")
tbr_count = cursor.fetchone()[0]

cursor.execute("""
    SELECT 
        SUBSTR(date_added, 1, 4) as year,
        COUNT(*) as added
    FROM books
    WHERE read_status = 'to-read' AND date_added != ''
    GROUP BY year
    ORDER BY year
""")
tbr_by_year = cursor.fetchall()

# --- Query 6: Summary stats ---
cursor.execute("SELECT COUNT(*) FROM books WHERE read_status = 'read'")
total_read = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM books WHERE read_status = 'did-not-finish'")
total_dnf = cursor.fetchone()[0]

conn.close()

# --- Build HTML ---
html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>My Reading Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Georgia', serif;
            background: #faf7f2;
            color: #2c2c2c;
            padding: 30px;
        }}
        h1 {{
            text-align: center;
            font-size: 2.2em;
            color: #5a3e2b;
            margin-bottom: 8px;
        }}
        .subtitle {{
            text-align: center;
            color: #888;
            margin-bottom: 40px;
            font-style: italic;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
            gap: 20px;
            margin-bottom: 40px;
        }}
        .stat-card {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            text-align: center;
            box-shadow: 0 2px 8px rgba(0,0,0,0.07);
            border-top: 4px solid #c8a97e;
        }}
        .stat-number {{
            font-size: 2.4em;
            font-weight: bold;
            color: #5a3e2b;
        }}
        .stat-label {{
            font-size: 0.85em;
            color: #888;
            margin-top: 6px;
        }}
        .charts-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 30px;
            margin-bottom: 40px;
        }}
        .chart-card {{
            background: white;
            border-radius: 12px;
            padding: 28px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.07);
        }}
        .chart-card h2 {{
            font-size: 1.1em;
            color: #5a3e2b;
            margin-bottom: 20px;
        }}
        .authors-table {{
            background: white;
            border-radius: 12px;
            padding: 28px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.07);
            margin-bottom: 30px;
        }}
        .authors-table h2 {{
            font-size: 1.1em;
            color: #5a3e2b;
            margin-bottom: 20px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th {{
            text-align: left;
            padding: 10px 12px;
            background: #faf7f2;
            color: #5a3e2b;
            font-size: 0.85em;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        td {{
            padding: 10px 12px;
            border-bottom: 1px solid #f0ebe3;
            font-size: 0.95em;
        }}
        tr:last-child td {{ border-bottom: none; }}
        tr:hover td {{ background: #faf7f2; }}
        .stars {{ color: #c8a97e; }}
    </style>
</head>
<body>
    <h1>📚 My Reading Dashboard</h1>
    <p class="subtitle">Powered by StoryGraph data</p>

    <div class="stats-grid">
        <div class="stat-card">
            <div class="stat-number">{total_read}</div>
            <div class="stat-label">Books Read</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">{tbr_count}</div>
            <div class="stat-label">On TBR List</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">{avg_rating}</div>
            <div class="stat-label">Avg Star Rating</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">{total_dnf}</div>
            <div class="stat-label">Did Not Finish</div>
        </div>
    </div>

    <div class="charts-grid">
        <div class="chart-card">
            <h2>📅 Books Read Per Year</h2>
            <canvas id="yearChart"></canvas>
        </div>
        <div class="chart-card">
            <h2>⭐ Star Rating Distribution</h2>
            <canvas id="ratingChart"></canvas>
        </div>
        <div class="chart-card">
            <h2>📚 TBR Books Added Per Year</h2>
            <canvas id="tbrChart"></canvas>
        </div>
    </div>

    <div class="authors-table">
        <h2>✍️ Most Read Authors</h2>
        <table>
            <thead>
                <tr>
                    <th>#</th>
                    <th>Author</th>
                    <th>Books Read</th>
                    <th>Avg Rating</th>
                </tr>
            </thead>
            <tbody>
                {"".join(f'''<tr>
                    <td>{i+1}</td>
                    <td>{a[0]}</td>
                    <td>{a[1]}</td>
                    <td class="stars">{"★" * int(a[2]) if a[2] else "—"} {a[2] or ""}</td>
                </tr>''' for i, a in enumerate(top_authors))}
            </tbody>
        </table>
    </div>

    <script>
        const brown = '#c8a97e';
        const darkBrown = '#5a3e2b';
        const lightBrown = '#e8d5b7';

        // Books per year chart
        new Chart(document.getElementById('yearChart'), {{
            type: 'bar',
            data: {{
                labels: {json.dumps([r[0] for r in books_per_year])},
                datasets: [{{
                    label: 'Books Read',
                    data: {json.dumps([r[1] for r in books_per_year])},
                    backgroundColor: brown,
                    borderRadius: 6
                }}]
            }},
            options: {{ plugins: {{ legend: {{ display: false }} }}, scales: {{ y: {{ beginAtZero: true }} }} }}
        }});

        // Rating distribution chart
        new Chart(document.getElementById('ratingChart'), {{
            type: 'bar',
            data: {{
                labels: {json.dumps([str(r[0]) for r in rating_dist])},
                datasets: [{{
                    label: 'Books',
                    data: {json.dumps([r[1] for r in rating_dist])},
                    backgroundColor: darkBrown,
                    borderRadius: 6
                }}]
            }},
            options: {{ plugins: {{ legend: {{ display: false }} }}, scales: {{ y: {{ beginAtZero: true }} }} }}
        }});

        // TBR by year chart
        new Chart(document.getElementById('tbrChart'), {{
            type: 'bar',
            data: {{
                labels: {json.dumps([r[0] for r in tbr_by_year])},
                datasets: [{{
                    label: 'Books Added',
                    data: {json.dumps([r[1] for r in tbr_by_year])},
                    backgroundColor: lightBrown,
                    borderRadius: 6
                }}]
            }},
            options: {{ plugins: {{ legend: {{ display: false }} }}, scales: {{ y: {{ beginAtZero: true }} }} }}
        }});
    </script>
</body>
</html>"""

with open("dashboard.html", "w", encoding="utf-8") as f:
    f.write(html)

print("✅ Dashboard generated! Open dashboard.html in your browser.")
