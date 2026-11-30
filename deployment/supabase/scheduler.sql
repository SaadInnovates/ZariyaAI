-- Zariya: cloud scheduler inside Supabase (ADR-0011).
-- pg_cron fires on a UTC schedule; pg_net calls GitHub's API to start the ingestion workflow
-- ("workflow_dispatch"). Used because GitHub's own schedule/push triggers were not firing for this repo.
--
-- The GitHub token is NOT in this file: it is stored encrypted in Supabase Vault under the name
-- 'github_dispatch_token' (fine-grained PAT, repository ZariyaAI only, permission Actions: read & write).
-- Apply with: uv run python deployment/supabase/apply_scheduler.py   (reads GITHUB_DISPATCH_TOKEN from .env)
-- Idempotent: safe to re-run.

create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

-- Private schema: NOT exposed through Supabase's REST API (only "public" is), so nobody can call this over HTTP.
create schema if not exists zariya_ops;
revoke all on schema zariya_ops from public;

create or replace function zariya_ops.dispatch_workflow(workflow_file text, git_ref text default 'main')
returns bigint
language plpgsql
security definer
set search_path = zariya_ops, extensions, pg_temp
as $$
declare
    token text;
    request_id bigint;
begin
    select decrypted_secret into token from vault.decrypted_secrets where name = 'github_dispatch_token';
    if token is null then
        raise exception 'Vault secret github_dispatch_token is missing';
    end if;
    select net.http_post(
        url := 'https://api.github.com/repos/SaadInnovates/ZariyaAI/actions/workflows/' || workflow_file || '/dispatches',
        body := jsonb_build_object('ref', git_ref),
        headers := jsonb_build_object(
            'Authorization', 'Bearer ' || token,
            'Accept', 'application/vnd.github+json',
            'X-GitHub-Api-Version', '2022-11-28',
            'User-Agent', 'zariya-supabase-scheduler',
            'Content-Type', 'application/json'),
        timeout_milliseconds := 20000
    ) into request_id;
    return request_id;
end;
$$;

revoke all on function zariya_ops.dispatch_workflow(text, text) from public;

-- Schedules (UTC; PKT = UTC+5). cron.schedule() with an existing job name updates that job.
select cron.schedule('zariya-ingest-morning', '30 2 * * *',  $$select zariya_ops.dispatch_workflow('ingest-daily.yml')$$);  -- 07:30 PKT
select cron.schedule('zariya-ingest-evening', '0 14 * * *',  $$select zariya_ops.dispatch_workflow('ingest-daily.yml')$$);  -- 19:00 PKT
