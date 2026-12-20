# Android SOS companion

This repository includes a native Android safety companion in `app/`. Its trusted contacts can sync with the Streamlit site through the user's Supabase account.

## Open and run

1. Install Android Studio on a computer with the Android SDK.
2. Open this repository folder in Android Studio and allow Gradle to sync.
3. Connect an Android phone with USB debugging enabled, or create an Android emulator.
4. Select the `app` run configuration and press Run.
5. In the app, add a family/trusted contact and optionally a doctor, then save the contacts.
6. Try the manual SOS buttons first. They open the phone dialer or a prepared SMS; the user must place the call or send the text.

## Sync contacts with the website

1. In Supabase SQL Editor, run `supabase_contact_sync.sql` once.
2. Deploy the updated `main.py` to the Streamlit site.
3. In Android, enter the same Supabase project URL and anon / publishable key used by the website, then sign in with the same user account.
4. Choose **Upload local contacts** to send this device's contacts to the account, or **Download website contacts** to replace the device's contacts with the saved website contacts.

The Android app stores the project URL and public anon key locally, keeps the sign-in password only long enough to authenticate, and keeps the access token in memory. Never enter a `service_role` key. Sync is manual and uses the signed-in user's RLS permissions.

The app uses internet access for optional Supabase contact sync. It does not request SMS or call permissions, and it does not send messages in the background. Contact numbers are stored locally on the phone.

## Motion check limits

The optional motion check reads the accelerometer only while the app screen is open. A simple movement threshold can be triggered by ordinary activity and can miss tremors. It asks the user whether they are okay before offering an SOS draft. It is not medical monitoring and cannot identify panic attacks. Panic support remains a manual SOS action.

The project does not include a Gradle wrapper or a signed install package yet; Android Studio supplies the local build tools. Test the alert flow with non-emergency contacts before relying on it.
