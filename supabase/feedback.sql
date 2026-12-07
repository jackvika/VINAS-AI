-- The table of what readers mark in VINAS answers (static/feedback.js). Run it once in the SQL editor of the Supabase project.
-- It keeps no name, e-mail or address: only the topic, the question, the line that was marked and where it came from.
-- Anyone may add a mark and read the marks; no one may change or delete one through the public key.

create table if not exists public.feedback (
    id bigint generated always as identity primary key,
    created_at timestamptz not null default now(),
    topic text not null check (char_length(topic) between 1 and 200),
    question text not null check (char_length(question) between 1 and 600),
    sentence text not null check (char_length(sentence) between 1 and 1200),
    source text not null default '' check (char_length(source) <= 500),
    verdict smallint not null check (verdict in (-1, 1))
);

create index if not exists feedback_topic_verdict on public.feedback (topic, verdict);

alter table public.feedback enable row level security;

drop policy if exists "anyone may add a mark" on public.feedback;
create policy "anyone may add a mark" on public.feedback for insert to anon with check (true);

drop policy if exists "anyone may read the marks" on public.feedback;
create policy "anyone may read the marks" on public.feedback for select to anon using (true);

grant insert, select on public.feedback to anon;
