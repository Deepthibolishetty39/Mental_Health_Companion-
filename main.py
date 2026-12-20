import os
import time
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st
from google import genai
from google.genai.errors import ServerError
from supabase import Client, create_client
from transformers import pipeline

# ---------------------------------------------------------------------
# Page configuration
# ---------------------------------------------------------------------
st.set_page_config(page_title="Mental Health Companion", page_icon="💗", layout="wide")
st.markdown("""
<style>
.stApp { background: linear-gradient(150deg, #f4f8ff 0%, #fbf8ff 48%, #f5fbf8 100%); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #f0f4fb; }
[data-testid="stChatMessage"] { border: 1px solid #e4eaf2; border-radius: 16px; padding: 0.75rem 1rem; }
div.stButton > button { border-radius: 14px; min-height: 2.7rem; }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------
# Secrets and Supabase connection
# Add SUPABASE_URL, SUPABASE_ANON_KEY and GEMINI_API_KEY in Streamlit
# Cloud -> App -> Settings -> Secrets.
# ---------------------------------------------------------------------
def get_secret(name: str):
    try:
        return st.secrets.get(name) or os.getenv(name)
    except Exception:
        return os.getenv(name)


GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
SUPABASE_URL = get_secret("SUPABASE_URL")
SUPABASE_ANON_KEY = get_secret("SUPABASE_ANON_KEY")

if not GEMINI_API_KEY:
    st.error("GEMINI_API_KEY is missing. Add it in Streamlit Cloud → Settings → Secrets.")
    st.stop()

if not SUPABASE_URL or not SUPABASE_ANON_KEY:
    st.error(
        "Database is not configured yet. Add SUPABASE_URL and SUPABASE_ANON_KEY "
        "to Streamlit Cloud → Settings → Secrets. Follow the included setup guide."
    )
    st.stop()

gemini_client = genai.Client(api_key=GEMINI_API_KEY)


# Keep one Supabase client per Streamlit browser session. A globally cached
# client could accidentally share one user's JWT with another concurrent user.
if "supabase_client" not in st.session_state:
    st.session_state.supabase_client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
supabase: Client = st.session_state.supabase_client


def set_user_access_token(access_token: str):
    """Apply the signed-in user's JWT so Supabase RLS identifies auth.uid()."""
    supabase.postgrest.auth(access_token)


def get_current_user():
    return st.session_state.get("user")


def sign_out():
    for key in ("user", "access_token", "refresh_token", "messages", "supabase_client"):
        st.session_state.pop(key, None)
    st.rerun()


# ---------------------------------------------------------------------
# Authentication: each user signs in to see only their own private data.
# ---------------------------------------------------------------------
def authentication_screen():
    st.title("💗 Mental Health Companion")
    st.write("Sign in to securely save and access your chat, journal and mood history.")
    login_tab, signup_tab = st.tabs(["Sign in", "Create account"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Sign in", use_container_width=True)
        if submitted:
            try:
                auth_response = supabase.auth.sign_in_with_password(
                    {"email": email.strip(), "password": password}
                )
                session = auth_response.session
                user = auth_response.user
                if session and user:
                    st.session_state.user = user
                    st.session_state.access_token = session.access_token
                    st.session_state.refresh_token = session.refresh_token
                    st.success("Signed in successfully.")
                    st.rerun()
                st.error("Sign-in did not return a session. Check your email verification settings.")
            except Exception as exc:
                st.error(f"Sign-in failed: {exc}")

    with signup_tab:
        with st.form("signup_form"):
            new_email = st.text_input("Email address", key="signup_email")
            new_password = st.text_input("Password (at least 8 characters)", type="password")
            confirm_password = st.text_input("Confirm password", type="password")
            create_account = st.form_submit_button("Create account", use_container_width=True)
        if create_account:
            if not new_email.strip():
                st.warning("Enter your email address.")
            elif len(new_password) < 8:
                st.warning("Use a password with at least 8 characters.")
            elif new_password != confirm_password:
                st.warning("The passwords do not match.")
            else:
                try:
                    response = supabase.auth.sign_up(
                        {"email": new_email.strip(), "password": new_password}
                    )
                    if response.session and response.user:
                        st.session_state.user = response.user
                        st.session_state.access_token = response.session.access_token
                        st.session_state.refresh_token = response.session.refresh_token
                        st.success("Account created.")
                        st.rerun()
                    else:
                        st.success("Account created. Check your email to verify it, then sign in.")
                except Exception as exc:
                    st.error(f"Account creation failed: {exc}")

    st.caption(
        "Your journal and conversations may contain sensitive information. "
        "Use a strong password and do not enter details you would not want stored."
    )


if not get_current_user():
    authentication_screen()
    st.stop()

if not st.session_state.get("access_token"):
    st.warning("Your login session has expired. Please sign in again.")
    sign_out()

set_user_access_token(st.session_state.access_token)
user_id = str(st.session_state.user.id)

# ---------------------------------------------------------------------
# AI response and emotion detection
# ---------------------------------------------------------------------
def get_chatbot_response(user_input: str, mood: str) -> str:
    prompt = f"""
You are a friendly, empathetic mental health support assistant.
The user is feeling {mood}.
Respond with kindness, understanding, and practical supportive suggestions.
Keep the response fast and concise: use 1-3 short sentences and one practical next step.
Do not diagnose or claim to provide therapy or emergency care.
User says: "{user_input}"
"""
    # Use model names supported by the Google AI project configured by the owner.
    models = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    for model in models:
        for attempt in range(1):
            try:
                response = gemini_client.models.generate_content(
                    model=model,
                    contents=prompt,
                )
                if response.text:
                    return response.text
                return "I'm here to listen. Could you tell me a little more?"
            except ServerError:
                break
            except Exception:
                break
    return (
        "I'm sorry, the AI service is temporarily unavailable. "
        "Please try again in a little while."
    )


@st.cache_resource
def load_emotion_model():
    return pipeline(
        "text-classification",
        model="j-hartmann/emotion-english-distilroberta-base",
    )


with st.spinner("Loading the emotion detection model..."):
    emotion_model = load_emotion_model()

mood_tips = {
    "sadness": "Try journaling or calling a friend. Listening to your favorite music might help.",
    "joy": "Enjoy this moment! Maybe do something fun or share your happiness with someone.",
    "anger": "Try a short walk or some slow, deep breaths.",
    "fear": "Try grounding exercises or slow breathing to help you feel calmer.",
    "neutral": "Keep going! Maybe take a short break or stretch.",
    "surprise": "Take a moment to process your feelings.",
    "love": "Spread positivity or do something kind for yourself or others.",
}
mood_emoji = {
    "joy": "😄", "sadness": "😢", "anger": "😡", "fear": "😰",
    "neutral": "😐", "surprise": "😲", "love": "❤️",
}
label_friendly = {
    "joy": "Happy", "sadness": "Sad", "anger": "Angry", "fear": "Anxious",
    "neutral": "Neutral", "surprise": "Surprised", "love": "Love",
}


# ---------------------------------------------------------------------
# Database helpers. All queries are protected by the user's RLS JWT.
# ---------------------------------------------------------------------
def load_chat_history(limit: int = 100):
    response = (
        supabase.table("chat_history")
        .select("id,user_message,bot_response,detected_emotion,created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=False)
        .limit(limit)
        .execute()
    )
    return response.data or []


def load_moods(limit: int = 500):
    response = (
        supabase.table("mood_history")
        .select("id,mood,emotion_score,recorded_at")
        .eq("user_id", user_id)
        .order("recorded_at", desc=True)
        .limit(limit)
        .execute()
    )
    return response.data or []


def load_journal_entries(limit: int = 100):
    response = (
        supabase.table("journal_entries")
        .select("id,journal_text,mood,created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return response.data or []


def load_emergency_contact():
    response = (
        supabase.table("emergency_contacts")
        .select("family_name,family_phone,doctor_phone,updated_at")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else {}


def save_emergency_contact(family_name: str, family_phone: str, doctor_phone: str):
    supabase.table("emergency_contacts").upsert({
        "user_id": user_id,
        "family_name": family_name,
        "family_phone": family_phone,
        "doctor_phone": doctor_phone,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }, on_conflict="user_id").execute()


def save_chat_and_mood(user_message: str, bot_response: str, emotion: str, score: float):
    now = datetime.now(timezone.utc).isoformat()
    supabase.table("chat_history").insert({
        "user_id": user_id,
        "user_message": user_message,
        "bot_response": bot_response,
        "detected_emotion": emotion,
        "created_at": now,
    }).execute()
    supabase.table("mood_history").insert({
        "user_id": user_id,
        "mood": emotion,
        "emotion_score": float(score),
        "source": "chat",
        "recorded_at": now,
    }).execute()


# ---------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------
st.title("💗 Mental Health Companion")
st.caption(f"Signed in as {st.session_state.user.email}")
if st.sidebar.button("Sign out"):
    sign_out()

tab1, tab2, tab3, tab4 = st.tabs(["💬 Chat", "📓 Journal", "🌿 Relax", "🆘 SOS"])

# Load persisted data on each rerun; data is not dependent on session_state.
try:
    chat_rows = load_chat_history()
    mood_rows = load_moods()
    journal_rows = load_journal_entries()
except Exception as exc:
    st.error(
        "Could not read from Supabase. Confirm that you ran the SQL setup script "
        f"and configured the Streamlit secrets. Details: {exc}"
    )
    st.stop()

with tab1:
    st.header("A little support, when you need it")
    st.write("Share what’s on your mind, or tap a quick check-in to get started.")
    hour = datetime.now().hour
    if hour < 12:
        greeting = "Good morning! How are you feeling today?"
    elif hour < 18:
        greeting = "Good afternoon! How's your day going?"
    else:
        greeting = "Good evening! How are you feeling tonight?"
    st.write(greeting)

    quick_replies = ["I feel anxious", "I need a calming exercise", "I just want to talk"]
    quick_cols = st.columns(3)
    for index, prompt_text in enumerate(quick_replies):
        if quick_cols[index].button(prompt_text, key=f"quick_reply_{index}", use_container_width=True):
            st.session_state.pending_message = prompt_text
    typed_message = st.chat_input("What’s on your mind?")
    user_input = typed_message or st.session_state.pop("pending_message", None)
    if user_input:
        with st.spinner("Buddy is listening..."):
            result = emotion_model(user_input)[0]
            emotion = result["label"].lower()
            score = float(result.get("score", 0.0))
            reply = get_chatbot_response(user_input, emotion)
            tip = mood_tips.get(emotion, "")
            if tip:
                reply += f"\n\n💡 Tip: {tip}"
            try:
                save_chat_and_mood(user_input, reply, emotion, score)
                st.success("Your conversation and mood have been saved securely.")
                chat_rows = load_chat_history()
                mood_rows = load_moods()
            except Exception as exc:
                st.error(f"Your response was generated, but saving failed: {exc}")

    st.subheader("Conversation")
    if chat_rows:
        for row in chat_rows[-30:]:
            with st.chat_message("user", avatar="🧑"):
                st.write(row["user_message"])
            with st.chat_message("assistant", avatar="🤖"):
                st.write(row["bot_response"])
    else:
        st.info("Start a conversation with Buddy. Your saved messages will appear here.")

    st.sidebar.title("Mood History")
    st.sidebar.subheader("Recent Moods 💖")
    if mood_rows:
        for row in mood_rows[:5]:
            mood = (row.get("mood") or "neutral").lower()
            emoji = mood_emoji.get(mood, "❓")
            st.sidebar.markdown(f"**{emoji} {label_friendly.get(mood, mood.title())}**")
    else:
        st.sidebar.write("No moods detected yet.")

    st.sidebar.markdown("---")
    st.sidebar.subheader("Mood Distribution 🌈")
    if mood_rows:
        mood_counts = pd.Series([r["mood"] for r in mood_rows]).value_counts()
        for mood, count in mood_counts.items():
            emoji = mood_emoji.get(mood.lower(), "❓")
            st.sidebar.write(f"{emoji} {label_friendly.get(mood.lower(), mood.title())} ({count})")
            st.sidebar.progress(float(count / len(mood_rows)))
    else:
        st.sidebar.write("Your mood distribution will appear after a check-in.")

    with st.expander("Privacy and data controls"):
        st.write(
            "Your chat and mood records are saved to your account. Sign out to end this session. "
            "This prototype does not provide clinical diagnosis or emergency care."
        )
        if st.button("Delete all my chat and mood history", type="secondary"):
            try:
                supabase.table("chat_history").delete().eq("user_id", user_id).execute()
                supabase.table("mood_history").delete().eq("user_id", user_id).execute()
                st.success("Your chat and mood history has been deleted.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not delete records: {exc}")

with tab2:
    st.header("Your Personal Journal 📝")
    with st.form("journal_form", clear_on_submit=True):
        new_entry = st.text_area(
            "Write about your day, feelings, or anything you want:",
            height=160,
        )
        save_entry = st.form_submit_button("Save Entry")
    if save_entry:
        if new_entry.strip():
            try:
                supabase.table("journal_entries").insert({
                    "user_id": user_id,
                    "journal_text": new_entry.strip(),
                }).execute()
                st.success("Journal entry saved securely! ✨")
                journal_rows = load_journal_entries()
            except Exception as exc:
                st.error(f"Could not save your journal entry: {exc}")
        else:
            st.warning("Write something before saving.")

    st.divider()
    st.subheader("Previous Entries")
    if journal_rows:
        for entry in journal_rows:
            created = entry.get("created_at", "")
            try:
                created = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone().strftime("%d %b %Y, %I:%M %p")
            except Exception:
                pass
            with st.expander(created or "Journal entry"):
                st.write(entry["journal_text"])
                if entry.get("mood"):
                    st.caption(f"Mood: {entry['mood']}")
    else:
        st.info("No journal entries yet.")

    with st.expander("Journal privacy controls"):
        if st.button("Delete all my journal entries", type="secondary"):
            try:
                supabase.table("journal_entries").delete().eq("user_id", user_id).execute()
                st.success("Your journal entries have been deleted.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not delete journal entries: {exc}")

with tab3:
    st.header("Relax & Laugh 🌈")
    st.subheader("💨 Breathing Exercise")
    pattern = st.selectbox(
        "Choose your breathing pattern:",
        ["Box Breathing (4-4-4-4)", "4-7-8 Breathing"],
    )
    rounds = st.slider("How many cycles?", 1, 5, 3)
    if st.button("Start Breathing"):
        placeholder = st.empty()
        for _ in range(rounds):
            steps = (
                [("Inhale", 4), ("Hold", 4), ("Exhale", 4), ("Hold", 4)]
                if pattern == "Box Breathing (4-4-4-4)"
                else [("Inhale", 4), ("Hold", 7), ("Exhale", 8)]
            )
            for step, seconds in steps:
                placeholder.markdown(f"**{step}** for {seconds} seconds")
                time.sleep(seconds)
        placeholder.markdown("✅ Breathing exercise completed!")

    st.divider()
    st.subheader("😄 Mood Boosters")
    option = st.selectbox("What would you like?", ["Joke", "Motivational Tip"])
    if st.button("Get it!"):
        try:
            if option == "Joke":
                response = requests.get(
                    "https://official-joke-api.appspot.com/jokes/random", timeout=10
                )
                response.raise_for_status()
                joke = response.json()
                st.success(f"{joke['setup']}\n\n{joke['punchline']}")
            else:
                response = requests.get("https://zenquotes.io/api/random", timeout=10)
                response.raise_for_status()
                quote = response.json()[0]
                st.success(f"{quote['q']} — {quote['a']}")
        except Exception:
            st.error("Couldn't fetch this right now. Please try again later.")

with tab4:
    st.header("SOS and trusted contacts")
    st.warning(
        "This app does not monitor movement or automatically contact anyone. "
        "If you are in immediate danger, call your local emergency number now."
    )
    st.write("Your signed-in account can share these contacts with the Android app.")
    try:
        saved_contact = load_emergency_contact()
    except Exception:
        saved_contact = {}
        st.info("Run supabase_contact_sync.sql in Supabase SQL Editor to enable contact sync.")
    with st.form("trusted_contact_form"):
        contact_name = st.text_input(
            "Family / trusted contact name",
            value=saved_contact.get("family_name", ""),
            key="sos_contact_name",
        )
        contact_phone = st.text_input(
            "Family / trusted contact phone (include country code)",
            value=saved_contact.get("family_phone", ""),
            key="sos_contact_phone",
        )
        doctor_phone = st.text_input(
            "Doctor / second contact phone (optional)",
            value=saved_contact.get("doctor_phone", ""),
            key="sos_doctor_phone",
        )
        save_contacts = st.form_submit_button("Save and sync trusted contacts")
    if save_contacts:
        try:
            save_emergency_contact(contact_name.strip(), contact_phone.strip(), doctor_phone.strip())
            st.success("Trusted contacts saved to your private account. Android can download them after signing in.")
        except Exception as exc:
            st.error(f"Could not save contacts. Run the contact sync SQL migration first. Details: {exc}")
    if contact_phone.strip():
        import urllib.parse
        safe_phone = "".join(ch for ch in contact_phone if ch.isdigit() or ch == "+")
        display_name = contact_name.strip() or "trusted contact"
        sos_text = urllib.parse.quote("I need help. Please contact me as soon as possible.")
        call_col, sms_col = st.columns(2)
        call_col.link_button(f"Call {display_name}", f"tel:{safe_phone}", type="primary", use_container_width=True)
        sms_col.link_button("Prepare SOS text", f"sms:{safe_phone}?body={sos_text}", use_container_width=True)
        st.caption("Your phone will ask you to place the call or send the text. This app does not send it in the background.")
    else:
        st.info("Enter a contact number to enable call and text shortcuts. Contact details are not saved by this prototype.")
    st.caption(
        "Automatic tremor detection needs a phone sensor app that can send motion events to this service. "
        "Panic alerts also need an opt-in setting and a tested response plan."
    )
