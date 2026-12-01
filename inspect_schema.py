import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

conn = psycopg.connect(os.getenv('DATABASE_URL'))
cur = conn.cursor()
tables = ['album', 'artist', 'track', 'invoice', 'invoice_line', 'customer', 'genre']

for table in tables:
    cur.execute(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position",
        ('public', table),
    )
    print(table)
    for row in cur.fetchall():
        print(' ', row)
    print()

cur.close()
conn.close()
