# Mental Health Companion — persistent database setup

## What changed
- Supabase PostgreSQL stores chat conversations, journal entries and detected moods.
- Supabase Auth provides sign-up/sign-in.
- Row Level Security (RLS) ensures each signed-in user can access only their own records.
- The app reloads saved history from Supabase rather than relying on Streamlit session memory.
- Users can delete their own saved journal, chat and mood data from the app.

## 1. Create your Supabase project
1. Open https://supabase.com/ and create a project.
2. In Project Settings -> API, copy the Project URL and the `anon` / publishable key.
3. Never use the `service_role` key in this app.

## 2. Create the database tables
1. Open the Supabase project -> SQL Editor -> New query.
2. Paste all contents of `supabase_setup.sql`.
3. Run the query.
4. In Authentication -> Providers -> Email, keep email/password sign-in enabled.
   If email confirmation is enabled, new users must verify their email before signing in.

## 3. Configure Streamlit Cloud secrets
Open your Streamlit app -> Manage app / Settings -> Secrets and add:

GEMINI_API_KEY = "your Gemini API key"
SUPABASE_URL = "https://YOUR_PROJECT_ID.supabase.co"
SUPABASE_ANON_KEY = "your Supabase anon or publishable key"

Do not commit secrets to GitHub.

## 3a. Sync trusted contacts with Android
1. Open Supabase -> SQL Editor and run `supabase_contact_sync.sql` once. It adds a private per-user contacts table protected by Row Level Security.
2. Deploy the updated `main.py` so the website's SOS tab reads and saves that table.
3. In the Android app, enter the same Supabase project URL and anon / publishable key shown in Project Settings -> API.
4. Sign in with the same email and password used on the website. The Android app does not save the password or hard-code the key.
5. Choose **Upload local contacts** to replace the account's saved contacts with this device's entries, or **Download website contacts** to replace this device's entries with the website copy.

Never enter the Supabase `service_role` key in Android or Streamlit client code. Contact syncing uses the signed-in user's token and the table's per-user RLS policy. The app syncs contacts only when you choose upload or download.

## 4. Deploy
1. Replace the repository's `main.py` with this version.
2. Replace `requirements.txt` with the included version.
3. Add `supabase_setup.sql` to your repository (it is a setup script, not executed by Streamlit).
4. Commit and push to the GitHub branch connected to Streamlit Cloud.
5. Wait for Streamlit Cloud to finish rebuilding, then open the app URL.
6. Create an account, sign in, send a chat message, save a journal entry, refresh the page, and sign in again to verify persistence.

## Notes
- A user must sign in to save or view personal records.
- Each user sees only their own data because of RLS.
- The app stores chat text and journal text, which may be sensitive. Explain this clearly to users and restrict access to the database project.
- This is a supportive wellness prototype, not a diagnostic or treatment system.
- If you already have existing Streamlit secrets, preserve them and add the two Supabase entries.
