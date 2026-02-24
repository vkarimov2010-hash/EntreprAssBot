"""Quick script to show entrepreneur_bot database records."""
import psycopg2

conn = psycopg2.connect(
    host="localhost",
    port=5432,
    dbname="entrepreneur_bot",
    user="postgres",
    password="postgres",
)
cur = conn.cursor()

# Tables and counts
cur.execute("""
    SELECT table_name FROM information_schema.tables
    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
    ORDER BY table_name
""")
tables = [r[0] for r in cur.fetchall()]

print("=== entrepreneur_bot ===\n")
for t in tables:
    cur.execute(f'SELECT COUNT(*) FROM "{t}"')
    cnt = cur.fetchone()[0]
    print(f"{t}: {cnt} записей")

print("\n--- documents ---")
cur.execute(
    "SELECT id, title, filename, is_active, created_at FROM documents ORDER BY created_at DESC LIMIT 10"
)
for r in cur.fetchall():
    title = (r[1] or "")[:45]
    print(f"  {title} | active={r[3]} | {r[4]}")

print("\n--- users ---")
cur.execute("SELECT telegram_id, full_name, username FROM users LIMIT 10")
for r in cur.fetchall():
    print(f"  {r[0]} | {r[1] or '-'} | @{r[2] or '-'}")

print("\n--- conversations (последние 5) ---")
cur.execute(
    "SELECT id, user_id, query, created_at FROM conversations ORDER BY created_at DESC LIMIT 5"
)
for r in cur.fetchall():
    q = (r[2] or "")[:50]
    print(f"  {q}... | {r[3]}")

print("\n--- chunks (по документам) ---")
cur.execute(
    """
    SELECT d.title, COUNT(c.id) as cnt
    FROM documents d
    LEFT JOIN chunks c ON c.document_id = d.id
    GROUP BY d.id, d.title
"""
)
for r in cur.fetchall():
    print(f"  {r[0][:40]}: {r[1]} чанков")

cur.close()
conn.close()
