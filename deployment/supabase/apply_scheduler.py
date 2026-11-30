"""Apply deployment/supabase/scheduler.sql to the Supabase database and store the GitHub token in Vault.

    uv run python deployment/supabase/apply_scheduler.py           # install/update + show jobs
    uv run python deployment/supabase/apply_scheduler.py --test    # also fire one dispatch now and show GitHub's reply

Reads POSTGRES_* and GITHUB_DISPATCH_TOKEN from .env. The token is passed as a query parameter and never printed.
"""

import sys
import time
from pathlib import Path

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
env = dotenv_values(ROOT / ".env")
token = env.get("GITHUB_DISPATCH_TOKEN")
if not token:
    sys.exit("GITHUB_DISPATCH_TOKEN missing in .env")

conn = psycopg.connect(host=env["POSTGRES_HOST"], port=env["POSTGRES_PORT"], user=env["POSTGRES_USER"],
                       dbname=env["POSTGRES_DB"], password=env["POSTGRES_PASSWORD"],
                       sslmode=env.get("POSTGRES_SSLMODE") or "require", connect_timeout=15, autocommit=True)
with conn:
    existing = conn.execute("select id from vault.secrets where name = 'github_dispatch_token'").fetchone()
    if existing:
        conn.execute("select vault.update_secret(%s, %s)", (existing[0], token))
        print("Vault: github_dispatch_token updated")
    else:
        conn.execute("select vault.create_secret(%s, 'github_dispatch_token', %s)",
                     (token, "GitHub fine-grained PAT: Actions read/write on SaadInnovates/ZariyaAI"))
        print("Vault: github_dispatch_token created")

    conn.execute((ROOT / "deployment" / "supabase" / "scheduler.sql").read_text(encoding="utf-8"))
    print("scheduler.sql applied")
    for job in conn.execute("select jobname, schedule, active, command from cron.job where jobname like 'zariya-%' order by jobname"):
        print(f"  cron job {job[0]:24} {job[1]:12} active={job[2]}  {job[3]}")

    if "--test" in sys.argv:
        rid = conn.execute("select zariya_ops.dispatch_workflow('ingest-daily.yml')").fetchone()[0]
        print("test dispatch queued, pg_net request id", rid)
        for _ in range(30):
            row = conn.execute("select status_code, left(coalesce(content::text, ''), 200), error_msg "
                               "from net._http_response where id = %s", (rid,)).fetchone()
            if row:
                print(f"  GitHub replied HTTP {row[0]} (204 = workflow started) {row[1] or ''} {row[2] or ''}")
                break
            time.sleep(1)
        else:
            print("  no reply recorded yet (pg_net is asynchronous) - check again shortly")
