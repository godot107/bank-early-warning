"""Run a .sql file against the dev database (Entra auth), substituting ${VAR} from .env.   tools/run_sql.py sql/x.sql"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from common import connect_sql, load_env  # noqa: E402

load_env()
text = re.sub(r"\$\{(\w+)\}", lambda m: os.environ[m.group(1)], Path(sys.argv[1]).read_text())
conn = connect_sql()
conn.autocommit = True
cur = conn.cursor()
for batch in re.split(r"^\s*GO\s*$", text, flags=re.M | re.I):
    if batch.strip():
        cur.execute(batch)
print("ok:", sys.argv[1])
