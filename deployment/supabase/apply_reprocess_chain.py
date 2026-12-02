"""Install the self-stopping reprocess chain (reprocess_chain.sql) and optionally start workflows now.

    uv run python deployment/supabase/apply_reprocess_chain.py                       # install + run one check now
    uv run python deployment/supabase/apply_reprocess_chain.py --status              # show chain log + reprocess runs
    uv run python deployment/supabase/apply_reprocess_chain.py --dispatch FILE.yml   # start any workflow on main once

Reads POSTGRES_* from .env. The GitHub token stays in Supabase Vault (see scheduler.sql); it is never read here.
"""

import argparse
import time
from pathlib import Path

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
env = dotenv_values(ROOT / ".env")


def wait_reply(conn, rid: int) -> str:
    for _ in range(30):
        row = conn.execute("select status_code, left(coalesce(content::text, ''), 200), error_msg "
                           "from net._http_response where id = %s", (rid,)).fetchone()
        if row:
            return f"GitHub replied HTTP {row[0]} (204 = workflow started) {row[1] or ''} {row[2] or ''}".strip()
        time.sleep(1)
    return "no reply recorded yet (pg_net is asynchronous) - check again shortly"


parser = argparse.ArgumentParser()
parser.add_argument("--status", action="store_true")
parser.add_argument("--dispatch", metavar="WORKFLOW_FILE")
args = parser.parse_args()

conn = psycopg.connect(host=env["POSTGRES_HOST"], port=env["POSTGRES_PORT"], user=env["POSTGRES_USER"],
                       dbname=env["POSTGRES_DB"], password=env["POSTGRES_PASSWORD"],
                       sslmode=env.get("POSTGRES_SSLMODE") or "require", connect_timeout=15, autocommit=True)
with conn:
    if args.dispatch:
        rid = conn.execute("select zariya_ops.dispatch_workflow(%s)", (args.dispatch,)).fetchone()[0]
        print(f"{args.dispatch}: dispatch queued (pg_net request {rid}) -> {wait_reply(conn, rid)}")
    elif args.status:
        job = conn.execute("select schedule, active from cron.job where jobname = 'zariya-reprocess-chain'").fetchone()
        print("chain job:", f"{job[0]} active={job[1]}" if job else "not scheduled (finished, stopped or not installed)")
        for r in conn.execute("select logged_at, note from zariya_ops.dispatch_log order by logged_at desc limit 8"):
            print(f"  log {r[0]:%Y-%m-%d %H:%M} UTC  {r[1]}")
        for r in conn.execute("select id, status, started_at, finished_at, rows_inserted, "
                              "parameters->>'last_raw_fetch_id', left(error_summary, 90) "
                              "from ingestion_ingestionrun where job_name = 'ingest_amis_reprocess' "
                              "order by started_at desc limit 8"):
            print(f"  run #{r[0]} {r[1]:8} {r[2]:%m-%d %H:%M}->{r[3] and f'{r[3]:%m-%d %H:%M}'} inserted {r[4]} "
                  f"last id {r[5]} {r[6] or ''}")
    else:
        conn.execute((ROOT / "deployment" / "supabase" / "reprocess_chain.sql").read_text(encoding="utf-8"))
        print("reprocess_chain.sql applied")
        for job in conn.execute("select jobname, schedule, active from cron.job where jobname like 'zariya-%' order by jobname"):
            print(f"  cron job {job[0]:24} {job[1]:14} active={job[2]}")
        result = conn.execute("select zariya_ops.continue_amis_reprocess()").fetchone()[0]
        print("check now:", result)
        rid = conn.execute("select request_id from zariya_ops.dispatch_log order by id desc limit 1").fetchone()
        if result.startswith("dispatched") and rid and rid[0]:
            print("  ", wait_reply(conn, rid[0]))
