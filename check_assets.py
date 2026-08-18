import sys
sys.path.insert(0, '/usr/lib/python3/dist-packages')
import psycopg2

conn = psycopg2.connect(
    dbname='subscription', user='odoo_subs', password='sub',
    host='host.docker.internal', port=5432
)
cur = conn.cursor()

# Find all asset bundle attachments
cur.execute("SELECT id, name, checksum, create_date FROM ir_attachment WHERE name LIKE 'web.assets%' ORDER BY id")
rows = cur.fetchall()
print("Existing asset bundles:")
for r in rows:
    print(f"  ID={r[0]}, name={r[1]}, checksum={r[2][:20] if r[2] else 'None'}, created={r[3]}")

# Check what is at ID=1
cur.execute("SELECT id, name FROM ir_attachment WHERE id = 1")
row = cur.fetchone()
print(f"\nID 1: {row}")

# Delete old bundle cache records to force regeneration
cur.execute("DELETE FROM ir_attachment WHERE res_model = 'ir.ui.view' AND res_id = 0 AND url LIKE '/web/assets%'")
print(f"\nDeleted web_assets cache: {cur.rowcount}")

conn.commit()
cur.close()
conn.close()

print("\nDone. Restart Odoo to regenerate.")
