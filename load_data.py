import csv
import sqlite3

# Connect to (or create) the database
conn = sqlite3.connect("storygraph.db")
cursor = conn.cursor()

# Create the books table
cursor.execute("""
    DROP TABLE IF EXISTS books
""")

cursor.execute("""
    CREATE TABLE books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        author TEXT,
        format TEXT,
        read_status TEXT,
        date_added TEXT,
        last_date_read TEXT,
        star_rating REAL,
        moods TEXT,
        pace TEXT,
        owned TEXT
    )
""")

# Load CSV into the table
with open("storygraph_export.csv", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        rating = row["Star Rating"].strip()
        cursor.execute("""
            INSERT INTO books (title, author, format, read_status, date_added, last_date_read, star_rating, moods, pace, owned)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            row["Title"].strip(),
            row["Authors"].strip(),
            row["Format"].strip(),
            row["Read Status"].strip(),
            row["Date Added"].strip(),
            row["Last Date Read"].strip(),
            float(rating) if rating else None,
            row["Moods"].strip(),
            row["Pace"].strip(),
            row["Owned?"].strip()
        ))

conn.commit()
print(f"✅ Data loaded! {cursor.execute('SELECT COUNT(*) FROM books').fetchone()[0]} books imported.")
conn.close()
