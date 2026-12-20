-- Run once in Supabase SQL Editor to enable shared Android/Streamlit contacts.
-- The signed-in user can only read and change their own contact row.
create table if not exists public.emergency_contacts (
    user_id uuid primary key references auth.users(id) on delete cascade,
    family_name text not null default '',
    family_phone text not null default '',
    doctor_phone text not null default '',
    updated_at timestamptz not null default now()
);

alter table public.emergency_contacts enable row level security;

drop policy if exists "Users manage their own emergency contacts" on public.emergency_contacts;
create policy "Users manage their own emergency contacts"
on public.emergency_contacts for all
to authenticated
using (auth.uid() = user_id)
with check (auth.uid() = user_id);

grant usage on schema public to authenticated;
grant select, insert, update, delete on public.emergency_contacts to authenticated;
