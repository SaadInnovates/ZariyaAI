-- Zariya: keep re-running the AMIS reprocess workflow until it finishes (self-stopping), 2026-12-02.
-- Each GitHub run has a 330-minute budget and resumes where the previous one stopped (reprocess_amis --without-data),
-- so finishing the 34 Tier A commodities takes several runs in a row. Every 30 minutes this job:
--   * last reprocess run 'success'            -> removes itself (done)
--   * last run 'running' (< 6 h old)           -> waits
--   * 3 'failed' runs in a row, or 3 dispatches that never created a run -> removes itself (needs a human look)
--   * otherwise (partial / stale)              -> starts reprocess-amis.yml, at most once per 45 minutes
-- Needs scheduler.sql (zariya_ops.dispatch_workflow + Vault token). Apply: uv run python deployment/supabase/apply_reprocess_chain.py
-- Idempotent: safe to re-run (re-creates the job if it removed itself).

create table if not exists zariya_ops.dispatch_log (
    id bigserial primary key,
    workflow text not null,
    logged_at timestamptz not null default now(),
    request_id bigint,
    note text not null
);
revoke all on zariya_ops.dispatch_log from public;

create or replace function zariya_ops.continue_amis_reprocess()
returns text
language plpgsql
security definer
set search_path = zariya_ops, public, extensions, pg_temp
as $$
declare
    last_status text;
    last_started timestamptz;
    failed_in_row int;
    dispatches_without_run int;
    last_dispatch timestamptz;
    rid bigint;
    msg text;
begin
    select status, started_at into last_status, last_started
      from public.ingestion_ingestionrun where job_name = 'ingest_amis_reprocess'
     order by started_at desc limit 1;

    if last_status = 'success' then
        perform cron.unschedule('zariya-reprocess-chain');
        msg := 'finished: last reprocess run succeeded - chain removed';
    elsif last_status = 'running' and last_started > now() - interval '6 hours' then
        return 'waiting: run in progress since ' || last_started;
    else
        select count(*) into failed_in_row from (
            select status from public.ingestion_ingestionrun where job_name = 'ingest_amis_reprocess'
             order by started_at desc limit 3) s
         where status = 'failed';
        -- a workflow that fails BEFORE the job creates its run row (e.g. in a setup step) leaves no 'failed' run,
        -- so also count dispatches made since the latest run started
        select count(*) into dispatches_without_run from zariya_ops.dispatch_log
         where workflow = 'reprocess-amis.yml' and note like 'dispatched%'
           and logged_at > coalesce(last_started, '-infinity'::timestamptz);
        if failed_in_row = 3 then
            perform cron.unschedule('zariya-reprocess-chain');
            msg := 'stopped: 3 failed reprocess runs in a row - needs a look';
        elsif dispatches_without_run >= 3 then
            perform cron.unschedule('zariya-reprocess-chain');
            msg := 'stopped: 3 dispatches without a new run (workflow fails before the job starts) - needs a look';
        else
            select max(logged_at) into last_dispatch from zariya_ops.dispatch_log
             where workflow = 'reprocess-amis.yml' and note like 'dispatched%';
            if last_dispatch > now() - interval '45 minutes' then
                return 'waiting: dispatched at ' || last_dispatch;
            end if;
            rid := zariya_ops.dispatch_workflow('reprocess-amis.yml');
            insert into zariya_ops.dispatch_log (workflow, request_id, note)
            values ('reprocess-amis.yml', rid, 'dispatched (last run status: ' || coalesce(last_status, 'none') || ')');
            return 'dispatched, pg_net request ' || rid;
        end if;
    end if;
    insert into zariya_ops.dispatch_log (workflow, note) values ('reprocess-amis.yml', msg);
    return msg;
end;
$$;

revoke all on function zariya_ops.continue_amis_reprocess() from public;

select cron.schedule('zariya-reprocess-chain', '*/30 * * * *', $$select zariya_ops.continue_amis_reprocess()$$);
