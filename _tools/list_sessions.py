"""列出本地库里最近的会话，供截图定位用（只读，不改库）。"""

import sqlite3
import sys

DB = sys.argv[1] if len(sys.argv) > 1 else r"_tools\m1.db"

conn = sqlite3.connect(DB)
tables = [row[0] for row in conn.execute(
    "select name from sqlite_master where type='table' order by name")]
print("表:", tables)

for table in tables:
    if "session" not in table.lower():
        continue
    cols = [row[1] for row in conn.execute(f"pragma table_info({table})")]
    print(f"\n{table} 列:", cols)
    order = "created_at" if "created_at" in cols else "rowid"
    rows = list(conn.execute(
        f"select {','.join(cols)} from {table} order by {order} desc limit 5"))
    for row in rows:
        print("  ", dict(zip(cols, row)))
