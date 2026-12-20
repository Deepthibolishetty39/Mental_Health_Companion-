package com.companion.sos

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.net.Uri
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.ArrayDeque

class MainActivity : Activity(), SensorEventListener {
    private val prefs by lazy { getSharedPreferences("trusted_contacts", Context.MODE_PRIVATE) }
    private lateinit var sensors: SensorManager
    private var accelerometer: Sensor? = null
    private lateinit var status: TextView
    private lateinit var monitorButton: Button
    private lateinit var nameInput: EditText
    private lateinit var phoneInput: EditText
    private lateinit var doctorInput: EditText
    private lateinit var supabaseUrlInput: EditText
    private lateinit var anonKeyInput: EditText
    private lateinit var emailInput: EditText
    private lateinit var passwordInput: EditText
    private lateinit var syncStatus: TextView
    private var accessToken: String? = null
    private var signedInUserId: String? = null
    private val recentPeaks = ArrayDeque<Long>()
    private var monitoring = false
    private var lastAlertAt = 0L
    private var gravity = FloatArray(3)
    private var gravityReady = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        clearFictionalContacts()
        sensors = getSystemService(SENSOR_SERVICE) as SensorManager
        accelerometer = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        buildScreen()
    }

    private fun buildScreen() {
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(22), dp(24), dp(22), dp(28))
            setBackgroundColor(Color.rgb(246, 248, 252))
        }
        val scroll = ScrollView(this).apply { addView(page) }
        setContentView(scroll)

        page.addView(text("Your safety plan", 28, Color.rgb(32, 52, 82), true))
        page.addView(text("Set trusted contacts, or ask for help with one tap.", 16, Color.DKGRAY))
        page.addView(text("Emergency services", 19, Color.rgb(32, 52, 82), true, 20))
        page.addView(text("If you are in immediate danger, call your local emergency number. This app is not an emergency service.", 14, Color.DKGRAY))

        page.addView(text("Trusted family contact", 18, Color.rgb(32, 52, 82), true, 20))
        nameInput = field("Name", "contact_name")
        phoneInput = field("Phone number with country code", "contact_phone", phone = true)
        page.addView(nameInput)
        page.addView(phoneInput)
        page.addView(text("Doctor or second contact (optional)", 16, Color.rgb(32, 52, 82), true, 12))
        doctorInput = field("Phone number with country code", "doctor_phone", phone = true)
        page.addView(doctorInput)
        page.addView(button("Save contacts on this device") { saveContacts() })

        page.addView(text("Sync with Streamlit / Supabase", 19, Color.rgb(32, 52, 82), true, 24))
        page.addView(text("Use the same account as the website. The public anon key is safe to use with Row Level Security; never enter a service-role key.", 14, Color.DKGRAY))
        supabaseUrlInput = field("Supabase project URL (https://…supabase.co)", "supabase_url")
        anonKeyInput = field("Supabase anon / publishable key", "supabase_anon_key")
        emailInput = field("Account email", "sync_email")
        passwordInput = field("Account password (not stored)", "", password = true)
        page.addView(supabaseUrlInput)
        page.addView(anonKeyInput)
        page.addView(emailInput)
        page.addView(passwordInput)
        page.addView(button("Sign in to Supabase") { signInToSupabase() })
        syncStatus = text("Not connected. Sign in with the same Supabase account used on the website.", 14, Color.DKGRAY)
        page.addView(syncStatus)
        val syncButtons = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        syncButtons.addView(button("Upload local contacts") { uploadContacts() }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        syncButtons.addView(button("Download website contacts") { downloadContacts() }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        page.addView(syncButtons)

        page.addView(text("Ask for help", 19, Color.rgb(32, 52, 82), true, 24))
        page.addView(text("The next buttons open your phone app. Review and send the text yourself; no SMS is sent automatically.", 14, Color.DKGRAY))
        page.addView(button("🆘  I need help — prepare SOS text", true) { confirmAndPrepareSms("I need help. Please contact me as soon as possible.") })
        page.addView(button("Call a trusted contact") { chooseContact("Call") { callNumber -> dialNumber(callNumber) } })

        page.addView(text("Tremor-like movement check", 19, Color.rgb(32, 52, 82), true, 24))
        status = text("Monitoring is off. Motion is checked only while this screen is open.", 14, Color.DKGRAY)
        page.addView(status)
        monitorButton = button("Start motion check") { toggleMonitoring() }
        page.addView(monitorButton)
        page.addView(text("This is an experimental motion threshold, not a diagnosis. Ordinary movement can trigger it, and a real tremor may not. When a pattern is noticed, the app asks you before opening an SOS text. Panic attacks cannot be identified reliably from motion sensors, so use the manual SOS button.", 13, Color.GRAY, top = 10))

        page.addView(text("Contacts are stored locally and sync only when you choose. The app does not request SMS, call, location, or background sensor permissions.", 13, Color.GRAY, top = 20))
    }

    private fun field(hintText: String, key: String, phone: Boolean = false, password: Boolean = false): EditText = EditText(this).apply {
        hint = hintText
        textSize = 16f
        setSingleLine(true)
        if (phone) inputType = android.text.InputType.TYPE_CLASS_PHONE
        if (password) inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
        if (key.isNotBlank()) setText(prefs.getString(key, ""))
        setPadding(dp(14), dp(10), dp(14), dp(10))
        val params = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
        params.topMargin = dp(8)
        layoutParams = params
    }

    private fun text(value: String, size: Int, color: Int, bold: Boolean = false, top: Int = 8): TextView = TextView(this).apply {
        text = value
        textSize = size.toFloat()
        setTextColor(color)
        if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
        val params = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
        params.topMargin = dp(top)
        layoutParams = params
    }

    private fun button(label: String, primary: Boolean = false, action: () -> Unit): Button = Button(this).apply {
        text = label
        isAllCaps = false
        textSize = 16f
        if (primary) setBackgroundColor(Color.rgb(190, 56, 70))
        if (primary) setTextColor(Color.WHITE)
        val params = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
        params.topMargin = dp(10)
        layoutParams = params
        setOnClickListener { action() }
    }

    private fun saveContacts() {
        prefs.edit()
            .putString("contact_name", nameInput.text.toString().trim())
            .putString("contact_phone", phoneInput.text.toString().trim())
            .putString("doctor_phone", doctorInput.text.toString().trim())
            .apply()
        toast("Trusted contacts saved on this device. Use Upload local contacts to sync them.")
    }

    private fun clearFictionalContacts() {
        if (prefs.getString("contact_name", "")?.startsWith("TEST ONLY") == true) {
            prefs.edit().remove("contact_name").remove("contact_phone").remove("doctor_phone").apply()
        }
    }

    private fun signInToSupabase() {
        val baseUrl = supabaseUrlInput.text.toString().trim().trimEnd('/')
        val anonKey = anonKeyInput.text.toString().trim()
        val email = emailInput.text.toString().trim()
        val password = passwordInput.text.toString()
        if (!baseUrl.startsWith("https://")) {
            toast("Enter the HTTPS Supabase project URL.")
            return
        }
        if (anonKey.isBlank() || email.isBlank() || password.isBlank()) {
            toast("Enter the anon key, account email, and password.")
            return
        }
        prefs.edit().putString("supabase_url", baseUrl).putString("supabase_anon_key", anonKey).apply()
        runNetwork("Signing in…") {
            val body = JSONObject().put("email", email).put("password", password)
            val response = JSONObject(httpRequest(
                "$baseUrl/auth/v1/token?grant_type=password", "POST", anonKey, null, body.toString()
            ))
            val user = response.optJSONObject("user")
                ?: throw IllegalStateException(response.optString("msg", "Sign-in failed. Check your account and email verification."))
            val token = response.optString("access_token")
            val id = user.optString("id")
            if (token.isBlank() || id.isBlank()) throw IllegalStateException("Supabase did not return a signed-in session.")
            accessToken = token
            signedInUserId = id
            runOnUiThread {
                passwordInput.setText("")
                syncStatus.text = "Signed in as $email. Contacts are still local until you upload or download."
            }
            "Signed in. Choose upload or download to sync contacts."
        }
    }

    private fun uploadContacts() {
        val token = accessToken
        val userId = signedInUserId
        if (token.isNullOrBlank() || userId.isNullOrBlank()) {
            toast("Sign in to the same Supabase account first.")
            return
        }
        val body = JSONObject()
            .put("user_id", userId)
            .put("family_name", nameInput.text.toString().trim())
            .put("family_phone", phoneInput.text.toString().trim())
            .put("doctor_phone", doctorInput.text.toString().trim())
        runNetwork("Uploading contacts…") {
            val baseUrl = prefs.getString("supabase_url", "").orEmpty()
            val anonKey = prefs.getString("supabase_anon_key", "").orEmpty()
            httpRequest(
                "$baseUrl/rest/v1/emergency_contacts?on_conflict=user_id",
                "POST", anonKey, token, body.toString(),
                "resolution=merge-duplicates,return=minimal"
            )
            "Contacts uploaded to this account."
        }
    }

    private fun downloadContacts() {
        val token = accessToken
        val userId = signedInUserId
        if (token.isNullOrBlank() || userId.isNullOrBlank()) {
            toast("Sign in to the same Supabase account first.")
            return
        }
        runNetwork("Downloading contacts…") {
            val baseUrl = prefs.getString("supabase_url", "").orEmpty()
            val anonKey = prefs.getString("supabase_anon_key", "").orEmpty()
            val url = "$baseUrl/rest/v1/emergency_contacts?select=family_name,family_phone,doctor_phone&user_id=eq.${Uri.encode(userId)}&limit=1"
            val rows = JSONArray(httpRequest(url, "GET", anonKey, token))
            if (rows.length() == 0) throw IllegalStateException("No contacts are saved on the website yet.")
            val row = rows.getJSONObject(0)
            val familyName = row.optString("family_name", "")
            val familyPhone = row.optString("family_phone", "")
            val doctorPhone = row.optString("doctor_phone", "")
            prefs.edit().putString("contact_name", familyName).putString("contact_phone", familyPhone)
                .putString("doctor_phone", doctorPhone).apply()
            runOnUiThread {
                nameInput.setText(familyName)
                phoneInput.setText(familyPhone)
                doctorInput.setText(doctorPhone)
            }
            "Contacts downloaded from the website and saved on this device."
        }
    }

    private fun runNetwork(startMessage: String, task: () -> String) {
        syncStatus.text = startMessage
        Thread {
            try {
                val result = task()
                runOnUiThread { syncStatus.text = result }
            } catch (error: Exception) {
                val message = error.message?.take(180) ?: "Check the Supabase settings and try again."
                runOnUiThread { syncStatus.text = "Sync failed: $message" }
            }
        }.start()
    }

    private fun httpRequest(
        requestUrl: String,
        method: String,
        anonKey: String,
        bearerToken: String?,
        body: String? = null,
        prefer: String? = null
    ): String {
        val connection = (URL(requestUrl).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 15_000
            readTimeout = 15_000
            setRequestProperty("apikey", anonKey)
            setRequestProperty("Accept", "application/json")
            if (bearerToken != null) setRequestProperty("Authorization", "Bearer $bearerToken")
            if (body != null) {
                setRequestProperty("Content-Type", "application/json")
                doOutput = true
            }
            if (prefer != null) setRequestProperty("Prefer", prefer)
        }
        try {
            if (body != null) connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val content = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (code !in 200..299) {
                val detail = try {
                    val json = JSONObject(content)
                    json.optString("message").ifBlank { json.optString("msg") }.ifBlank { "HTTP $code" }
                } catch (_: Exception) { "HTTP $code" }
                throw IllegalStateException(detail)
            }
            return content
        } finally {
            connection.disconnect()
        }
    }

    private fun dialNumber(phone: String) {
        try {
            startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$phone")))
        } catch (_: Exception) {
            toast("No phone app is available.")
        }
    }

    private fun confirmAndPrepareSms(message: String) {
        chooseContact("Text which contact?") { phone ->
            AlertDialog.Builder(this)
                .setTitle("Prepare SOS text?")
                .setMessage("Your messaging app will open with a draft. Review it and send it yourself.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Open messages") { _, _ -> openSms(phone, message) }
                .show()
        }
    }

    private fun openSms(number: String, message: String) {
        try {
            val intent = Intent(Intent.ACTION_SENDTO).apply {
                data = Uri.parse("smsto:${Uri.encode(number)}")
                putExtra("sms_body", message)
            }
            startActivity(intent)
        } catch (_: Exception) {
            toast("No messaging app is available.")
        }
    }

    private fun chooseContact(title: String, onSelected: (String) -> Unit) {
        val contacts = listOf(
            (prefs.getString("contact_name", "")?.trim().takeUnless { it.isNullOrBlank() } ?: "Family / trusted contact") to prefs.getString("contact_phone", "").orEmpty().trim(),
            "Doctor / second contact" to prefs.getString("doctor_phone", "").orEmpty().trim()
        ).filter { it.second.isNotBlank() }
        if (contacts.isEmpty()) {
            toast("Save a trusted contact phone number first.")
            return
        }
        val labels = contacts.map { "${it.first} — ${it.second}" }.toTypedArray()
        AlertDialog.Builder(this).setTitle(title).setItems(labels) { _, which -> onSelected(contacts[which].second) }.show()
    }

    private fun toggleMonitoring() {
        val sensor = accelerometer
        if (sensor == null) {
            toast("This device does not provide an accelerometer.")
            return
        }
        monitoring = !monitoring
        if (monitoring) {
            gravityReady = false
            recentPeaks.clear()
            sensors.registerListener(this, sensor, SensorManager.SENSOR_DELAY_GAME)
            monitorButton.text = "Stop motion check"
            status.text = "Motion check is on while this screen stays open."
        } else {
            sensors.unregisterListener(this)
            monitorButton.text = "Start motion check"
            status.text = "Monitoring is off."
        }
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (!monitoring || event.sensor.type != Sensor.TYPE_ACCELEROMETER) return
        val alpha = 0.88f
        for (i in 0..2) gravity[i] = if (!gravityReady) event.values[i] else alpha * gravity[i] + (1 - alpha) * event.values[i]
        gravityReady = true
        val x = event.values[0] - gravity[0]
        val y = event.values[1] - gravity[1]
        val z = event.values[2] - gravity[2]
        val magnitude = kotlin.math.sqrt(x * x + y * y + z * z)
        val now = System.currentTimeMillis()
        while (recentPeaks.isNotEmpty() && now - recentPeaks.first() > 8_000) recentPeaks.removeFirst()
        if (magnitude > 2.2f) recentPeaks.addLast(now)
        if (recentPeaks.size >= 7 && now - lastAlertAt > 60_000) {
            lastAlertAt = now
            recentPeaks.clear()
            runOnUiThread {
                AlertDialog.Builder(this)
                    .setTitle("Repeated movement noticed")
                    .setMessage("Are you okay? This may be ordinary movement. If you want help, prepare an SOS text for your trusted contact.")
                    .setNegativeButton("I’m okay", null)
                    .setPositiveButton("Prepare SOS") { _, _ -> confirmAndPrepareSms("I may need help. Please check in with me.") }
                    .show()
            }
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    override fun onPause() {
        super.onPause()
        if (monitoring) {
            sensors.unregisterListener(this)
            monitoring = false
            if (::monitorButton.isInitialized) monitorButton.text = "Start motion check"
            if (::status.isInitialized) status.text = "Motion check paused when the app left the screen."
        }
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun toast(message: String) = Toast.makeText(this, message, Toast.LENGTH_LONG).show()
}

