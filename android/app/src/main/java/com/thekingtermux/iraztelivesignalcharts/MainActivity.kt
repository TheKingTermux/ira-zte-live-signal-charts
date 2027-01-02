package com.thekingtermux.iraztelivesignalcharts

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.content.Intent
import android.content.ClipData
import android.content.ContentValues
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import android.provider.Settings
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebViewClient
import androidx.core.content.FileProvider
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Catatan error native (ring buffer) yang ikut diekspor ke debug JSON. Error yang sama berulang digabung
 * (hitungan "count"); nilai panjang dipotong dan nama berisi authorization/cookie/token/password/secret
 * disamarkan.
 */
private fun formatLocalAndWib(date: Date): String {
    val zone = java.util.TimeZone.getDefault()
    val offset = zone.getOffset(date.time)
    val local = SimpleDateFormat("dd MMM yyyy HH:mm:ss", Locale("id", "ID")).format(date)
    val label = when (offset) {
        7 * 60 * 60 * 1000 -> "WIB"
        8 * 60 * 60 * 1000 -> "WITA"
        9 * 60 * 60 * 1000 -> "WIT"
        else -> zone.getDisplayName(zone.inDaylightTime(date), java.util.TimeZone.SHORT, Locale.US)
    }
    if (label == "WIB") return "$local WIB"
    val wib = SimpleDateFormat("dd MMM yyyy HH:mm:ss 'WIB'", Locale("id", "ID")).apply {
        timeZone = java.util.TimeZone.getTimeZone("Asia/Jakarta")
    }.format(date)
    return "$local $label | $wib"
}

class ErrorLog(private val maxEntries: Int = 200) {
    private val entries = ArrayList<JSONObject>()
    private val index = HashMap<String, JSONObject>()
    private var sequence = 0
    private val secretName = Regex("authorization|cookie|token|password|secret|api[-_]?key|private[_-]?key|session", RegexOption.IGNORE_CASE)
    private val secretValue = Regex("(password|token|cookie|authorization|secret|api[-_]?key|private[_-]?key|session[_-]?token)(\\s*[=:]\\s*)[\"']?[^,\\s\"'&}]+", RegexOption.IGNORE_CASE)
    private val bearerValue = Regex("Bearer\\s+[A-Za-z0-9._~+/-]+=*", RegexOption.IGNORE_CASE)

    private fun sanitizeText(value: String): String =
        bearerValue.replace(secretValue.replace(value.take(600), "$1$2[REDACTED]"), "Bearer [REDACTED]")

    private fun clean(value: Any?, depth: Int = 0): Any? {
        if (depth > 4) return "…"
        return when (value) {
            null -> JSONObject.NULL
            is Boolean, is Int, is Long, is Double, is Float -> value
            is String -> sanitizeText(value)
            is Map<*, *> -> JSONObject().also { out ->
                for ((key, item) in value.entries.take(60)) {
                    val name = key.toString()
                    out.put(name, if (secretName.containsMatchIn(name)) "[disembunyikan]" else clean(item, depth + 1))
                }
            }
            is Iterable<*> -> JSONArray().also { out -> for (item in value.take(50)) out.put(clean(item, depth + 1)) }
            else -> value.toString().take(600)
        }
    }

    @Synchronized
    fun add(
        source: String, operation: String, message: String, details: Map<String, Any?> = emptyMap(),
        dedupeKey: String? = null, level: String = "error",
    ) {
        val now = formatLocalAndWib(Date())
        if (dedupeKey != null) {
            val existing = index[dedupeKey]
            if (existing != null) {
                existing.put("count", existing.optInt("count", 1) + 1)
                existing.put("last_seen", now)
                return
            }
        }
        sequence++
        val entry = JSONObject()
            .put("id", sequence).put("time", now).put("last_seen", now).put("count", 1).put("level", level)
            .put("source", source).put("operation", operation).put("message", clean(message))
            .put("details", clean(details))
        entries.add(entry)
        if (dedupeKey != null) index[dedupeKey] = entry
        while (entries.size > maxEntries) {
            val dropped = entries.removeAt(0)
            index.entries.removeAll { it.value === dropped }
        }
    }

    @Synchronized
    fun snapshot(): String = JSONArray(entries).toString()
}

class MainActivity : Activity() {
    private lateinit var webView: WebView
    private val repository = "TheKingTermux/ira-zte-live-signal-charts"
    private var pendingTktExportBytes: ByteArray? = null
    private var pendingTktImportPassword: String? = null
    private var pendingTktImportMode: String = "merge"
    private var pendingTktImportCategories: Set<String> = setOf("configuration", "preferences", "monitoring", "devices", "events", "data_usage", "wan_diagnostics")
    private var pendingTktRestoreBytes: ByteArray? = null
    private var pendingTktRestorePassword: String? = null
    private var pendingTktRestoreMode: String = "merge"
    private var pendingTktRestoreCategories: Set<String> = emptySet()
    private val requestCreateTkt = 7411
    private val requestOpenTkt = 7412
    private val requestCreateIdentity = 7413
    private val requestOpenIdentity = 7414

    // True bila proses renderer WebView dimatikan sistem; saat itu WebView lama tak bisa dipakai lagi.
    private var rendererGone = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        errorLog.add("lifecycle", "activity_created", "MainActivity created.", mapOf("saved_state_present" to (savedInstanceState != null)), level = "info")
        PersistentAndroidDiagnostics.append(this, "lifecycle", "activity_created", "MainActivity created.", "info", mapOf("saved_state_present" to (savedInstanceState != null)))
        // Latar gelap sejak awal agar tidak ada kilatan putih sebelum splash screen tampil.
        window.setBackgroundDrawable(ColorDrawable(Color.parseColor("#020617")))
        webView = WebView(this)
        webView.setBackgroundColor(Color.parseColor("#020617"))
        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        webView.webChromeClient = WebChromeClient()
        webView.webViewClient = object : WebViewClient() {
            // Renderer dimatikan sistem (mis. memori rendah saat aplikasi di latar belakang): buat ulang
            // WebView dengan mulus. Tanpa penanganan ini aplikasi ikut crash dan dibuka dari awal.
            override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                rendererGone = true
                errorLog.add("lifecycle", "webview_renderer_gone", "WebView renderer process terminated; Activity recreation requested.", mapOf("renderer_gone" to true), level = "warning")
                PersistentAndroidDiagnostics.append(this@MainActivity, "lifecycle", "webview_renderer_gone", "WebView renderer process terminated; Activity recreation requested.", "warning", mapOf("renderer_gone" to true))
                runOnUiThread { recreate() }
                return true
            }
        }
        webView.addJavascriptInterface(RouterBridge(), "AndroidBridge")
        setContentView(webView)
        BackupScheduler.schedule(this)
        PersistentAndroidDiagnostics.append(this, "backup", "scheduler_registered", "Daily WorkManager backup and startup catch-up were registered.", "info")
        // Verify the installed APK against its embedded canonical metadata and include
        // only safe publisher fields in the exported Debug Log.
        val artifactMetadata = ArtifactMetadataInspector.inspect(this)
        val artifactSignatureStatus = artifactMetadata.optString("signature_status", "unknown")
        val artifactTrustStatus = artifactMetadata.optString("trust_status", "unknown")
        errorLog.add(
            source = "artifact_metadata",
            operation = "android_apk_signature_inspection",
            message = "Installed APK metadata and signer fingerprint inspected.",
            details = mapOf(
                "title" to artifactMetadata.optString("title"),
                "author" to artifactMetadata.optString("author"),
                "owner" to artifactMetadata.optString("owner"),
                "archive_id" to artifactMetadata.optString("archive_id"),
                "signature_status" to artifactSignatureStatus,
                "trust_status" to artifactTrustStatus,
                "signer_sha256" to artifactMetadata.optString("signer_sha256")
            ),
            dedupeKey = "artifact_metadata:apk:$artifactSignatureStatus:$artifactTrustStatus",
            level = when (artifactSignatureStatus) { "valid" -> "success"; "invalid" -> "error"; else -> "warning" }
        )
        // Muat halaman hanya bila belum ada state yang bisa dipulihkan (mis. setelah proses dibunuh sistem).
        if (savedInstanceState == null || webView.restoreState(savedInstanceState) == null) {
            webView.loadUrl("file:///android_asset/index.html")
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (!rendererGone) webView.saveState(outState)
    }

    // launchMode singleTask: membuka aplikasi dari ikon/aplikasi lain hanya membawa Activity ke depan.
    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
    }

    override fun onResume() {
        super.onResume()
        errorLog.add("lifecycle", "activity_resumed", "MainActivity resumed.", level = "info")
        PersistentAndroidDiagnostics.append(this, "lifecycle", "activity_resumed", "MainActivity resumed.", "info")
        webView.onResume()
        // Segarkan data langsung saat kembali dari aplikasi lain, tanpa memuat ulang halaman.
        webView.evaluateJavascript("window.onTktBackupRestored && window.onTktBackupRestored();", null)
    }

    override fun onPause() {
        if (::webView.isInitialized) {
            errorLog.add("lifecycle", "activity_paused", "MainActivity paused; requesting synchronous WebView persistence flush.", level = "info")
            PersistentAndroidDiagnostics.append(this, "lifecycle", "activity_paused", "MainActivity paused; persistence flush requested.", "info")
            webView.evaluateJavascript("window.flushAndroidPersistence && window.flushAndroidPersistence('activity_paused');", null)
            webView.onPause()
        }
        super.onPause()
    }

    override fun onDestroy() {
        errorLog.add("lifecycle", "activity_destroyed", "MainActivity destroyed.", level = "info")
        PersistentAndroidDiagnostics.append(this, "lifecycle", "activity_destroyed", "MainActivity destroyed.", "info")
        if (::webView.isInitialized) webView.evaluateJavascript("window.stopRouterSessionKeeper && window.stopRouterSessionKeeper();", null)
        super.onDestroy()
    }

    private fun parseTktCategories(raw: String?): Set<String> {
        val allowed = setOf("configuration", "preferences", "monitoring", "devices", "events", "data_usage", "wan_diagnostics")
        if (raw.isNullOrBlank()) return allowed
        val parsed = JSONArray(raw)
        val selected = (0 until parsed.length()).mapNotNull { parsed.optString(it).takeIf { value -> value in allowed } }.toSet()
        require(selected.isNotEmpty()) { "Pilih minimal satu kategori backup." }
        return selected
    }

    @Deprecated("Deprecated in Android API; retained for minSdk 23 compatibility.")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK || data?.data == null) {
            if (requestCode == requestCreateTkt) {
                pendingTktExportBytes = null
                webView.evaluateJavascript("window.onTktBackupExport && window.onTktBackupExport(false, 'Ekspor backup dibatalkan.');", null)
            } else if (requestCode == requestOpenTkt) {
                pendingTktImportPassword = null
                pendingTktRestoreBytes = null
                pendingTktRestorePassword = null
                webView.evaluateJavascript("window.onTktBackupPreview && window.onTktBackupPreview(false, 'Pemilihan backup dibatalkan.');", null)
            } else if (requestCode == requestCreateIdentity) {
                pendingTktExportBytes = null
                webView.evaluateJavascript("window.onTktIdentityExport && window.onTktIdentityExport(false, 'Ekspor identitas dibatalkan.');", null)
            } else if (requestCode == requestOpenIdentity) {
                webView.evaluateJavascript("window.onTktPublicIdentityLoad && window.onTktPublicIdentityLoad(false, 'Pemilihan identitas dibatalkan.');", null)
            }
            return
        }
        val uri = data.data!!
        when (requestCode) {
            requestCreateTkt -> {
                val bytes = pendingTktExportBytes
                pendingTktExportBytes = null
                Thread {
                    try {
                        requireNotNull(bytes) { "Data backup tidak tersedia." }
                        contentResolver.openOutputStream(uri, "w")!!.use { it.write(bytes) }
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktBackupExport && window.onTktBackupExport(true, 'Backup .tkt berhasil disimpan dan diverifikasi.');", null)
                        }
                    } catch (error: Exception) {
                        logError("backup", "export_write", error)
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktBackupExport && window.onTktBackupExport(false, ${JSONObject.quote(error.localizedMessage ?: "Gagal menyimpan backup.")});", null)
                        }
                    }
                }.start()
            }
            requestCreateIdentity -> {
                val bytes = pendingTktExportBytes
                pendingTktExportBytes = null
                Thread {
                    try {
                        requireNotNull(bytes) { "Data identitas publik tidak tersedia." }
                        contentResolver.openOutputStream(uri, "w")!!.use { it.write(bytes) }
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktIdentityExport && window.onTktIdentityExport(true, 'Identitas publik berhasil diekspor.');", null)
                        }
                    } catch (error: Exception) {
                        logError("tkt_identity", "export_public_identity", error)
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktIdentityExport && window.onTktIdentityExport(false, ${JSONObject.quote(error.localizedMessage ?: "Gagal mengekspor identitas.")});", null)
                        }
                    }
                }.start()
            }
            requestOpenIdentity -> {
                Thread {
                    try {
                        val raw = contentResolver.openInputStream(uri)!!.use { input ->
                            val bytes = input.readBytes()
                            require(bytes.size <= 64 * 1024) { "File identitas publik terlalu besar." }
                            bytes.toString(Charsets.UTF_8)
                        }
                        JSONObject(raw)
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktPublicIdentityLoad && window.onTktPublicIdentityLoad(true, ${JSONObject.quote(raw)});", null)
                        }
                    } catch (error: Exception) {
                        logError("tkt_identity", "import_public_identity_file", error)
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktPublicIdentityLoad && window.onTktPublicIdentityLoad(false, ${JSONObject.quote(error.localizedMessage ?: "File identitas tidak valid.")});", null)
                        }
                    }
                }.start()
            }
            requestOpenTkt -> {
                val password = pendingTktImportPassword
                val mode = pendingTktImportMode
                val categories = pendingTktImportCategories
                pendingTktImportPassword = null
                Thread {
                    try {
                        val raw = contentResolver.openInputStream(uri)!!.use { input ->
                            val output = java.io.ByteArrayOutputStream()
                            val buffer = ByteArray(8192)
                            while (true) {
                                val count = input.read(buffer)
                                if (count < 0) break
                                require(output.size() + count <= TktArchive.MAX_ARCHIVE_BYTES) { "Ukuran backup melebihi batas 64 MB." }
                                output.write(buffer, 0, count)
                            }
                            output.toByteArray()
                        }
                        val preview = AndroidTktBackup.preview(this, raw, password, categories)
                        pendingTktRestoreBytes = raw
                        pendingTktRestorePassword = password
                        pendingTktRestoreMode = mode
                        pendingTktRestoreCategories = categories
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktBackupPreview && window.onTktBackupPreview(true, ${JSONObject.quote(preview.toString())});", null)
                        }
                    } catch (error: Exception) {
                        pendingTktRestoreBytes = null
                        pendingTktRestorePassword = null
                        logError("backup", "preview_failed", error, mapOf("mode" to mode))
                        runOnUiThread {
                            webView.evaluateJavascript("window.onTktBackupPreview && window.onTktBackupPreview(false, ${JSONObject.quote(error.localizedMessage ?: "Backup tidak valid.")});", null)
                        }
                    }
                }.start()
            }
        }
    }

    override fun onBackPressed() {
        if (webView.canGoBack()) webView.goBack() else super.onBackPressed()
    }

    private fun status(message: String, hasUpdate: Boolean = false) {
        val quoted = JSONObject.quote(message)
        val addButton = if (hasUpdate) """
            const btn = document.createElement('button');
            btn.id = 'apk-install-btn';
            btn.className = 'w-full bg-cyan-600 text-white text-xs px-3 py-2 rounded-xl';
            btn.textContent = 'Unduh & Pasang APK';
            btn.onclick = function() {
              document.getElementById('apk-update-status').textContent = 'Mengunduh APK...';
              AndroidBridge.downloadAndInstallApk(document.getElementById('apk-release-channel')?.value || 'stable');
            };
            section.appendChild(btn);
        """.trimIndent() else ""
        val script = """
            (function() {
              const section = document.getElementById('android-apk-updater');
              const status = document.getElementById('apk-update-status');
              if (status) status.textContent = $quoted;
              const old = document.getElementById('apk-install-btn');
              if (old) old.remove();
              if (section) { $addButton }
            })();
        """.trimIndent()
        runOnUiThread { webView.evaluateJavascript(script, null) }
    }

    // Hasil pemeriksaan update dikirim ke halaman (window.onApkUpdateResult di index.html).
    private fun updateResultToJs(result: JSONObject) {
        val script = "window.onApkUpdateResult && window.onApkUpdateResult($result);"
        runOnUiThread { webView.evaluateJavascript(script, null) }
    }

    // Progres unduhan untuk modal update (window.onApkDownloadProgress di index.html).
    private fun progress(percent: Double, downloaded: Long, total: Long, speed: Long, eta: Long) {
        val json = JSONObject().apply {
            put("percent", percent)
            put("downloaded", downloaded)
            put("total", total)
            put("speed", speed)
            put("eta", eta)
        }
        val script = "window.onApkDownloadProgress && window.onApkDownloadProgress($json);"
        runOnUiThread { webView.evaluateJavascript(script, null) }
    }

    // Hasil akhir unduhan/pemasangan untuk modal update (window.onApkDownloadDone di index.html).
    private fun downloadDone(ok: Boolean, message: String) {
        val script = "window.onApkDownloadDone && window.onApkDownloadDone($ok, ${JSONObject.quote(message)});"
        runOnUiThread { webView.evaluateJavascript(script, null) }
    }

    // Mengabarkan hasil ekspor ke halaman (window.onDiagnosticExport di index.html).
    private fun exportResult(ok: Boolean, message: String) {
        val script = "window.onDiagnosticExport && window.onDiagnosticExport($ok, ${JSONObject.quote(message)});"
        runOnUiThread { webView.evaluateJavascript(script, null) }
    }

    // Menyimpan salinan log ke Download/IRA ZTE. Android 10+ tidak butuh izin tambahan;
    // di versi lebih lama mengembalikan null (log tetap bisa dibagikan lewat share sheet).
    @SuppressLint("NewApi")
    private fun saveToDownloads(fileName: String, content: String): String? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return null
        return try {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, fileName)
                put(MediaStore.Downloads.MIME_TYPE, "application/json")
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/IRA ZTE")
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val resolver = contentResolver
            val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
            try {
                val stream = resolver.openOutputStream(uri) ?: error("Tidak bisa membuka file tujuan")
                stream.use { it.write(content.toByteArray(Charsets.UTF_8)) }
                values.clear()
                values.put(MediaStore.Downloads.IS_PENDING, 0)
                resolver.update(uri, values, null, null)
            } catch (e: Exception) {
                logError("export", "write_download", e, mapOf("file" to fileName))
                resolver.delete(uri, null, null)
                return null
            }
            "Download/IRA ZTE/$fileName"
        } catch (e: Exception) {
            logError("export", "save_download", e, mapOf("file" to fileName))
            null
        }
    }

    private data class ApkRelease(
        val version: String,
        val url: String,
        val name: String = "",
        val body: String = "",
        val publishedAt: String = "",
        val htmlUrl: String = "",
        val size: Long = 0L
    )

    // JSONObject.optString mengembalikan teks "null" untuk nilai JSON null, jadi ditangani terpisah.
    private fun JSONObject.stringOrEmpty(key: String): String = if (isNull(key)) "" else optString(key, "")

    private fun latestApk(channel: String): ApkRelease {
        val normalizedChannel = if (channel.equals("beta", true)) "beta" else "stable"
        val endpoint = "https://api.github.com/repos/$repository/releases?per_page=30"
        val conn = (URL(endpoint).openConnection() as HttpURLConnection).apply {
            connectTimeout = 10000
            readTimeout = 15000
            setRequestProperty("Accept", "application/vnd.github+json")
            setRequestProperty("User-Agent", "IRA-ZTE-Live-Signal-Charts-Android")
        }
        try {
            if (conn.responseCode !in 200..299) error("GitHub API HTTP ${conn.responseCode}")
            val body = conn.inputStream.bufferedReader().use { it.readText() }
            val array = JSONArray(body)
            // Stable: hanya rilis resmi. Beta: prarilis dan rilis resmi (versi tertinggi menang).
            // Diurutkan menurut NOMOR VERSI, bukan urutan tanggal dari GitHub (dev.10 harus di atas dev.9).
            val releases = (0 until array.length()).mapNotNull { array.optJSONObject(it) }
                .filterNot { it.optBoolean("draft") }
                .filter { normalizedChannel == "beta" || !it.optBoolean("prerelease") }
                .sortedWith(Comparator { a, b -> compareVersions(b.optString("tag_name"), a.optString("tag_name")) })
            for (release in releases) {
                val assets = release.optJSONArray("assets") ?: JSONArray()
                for (i in 0 until assets.length()) {
                    val asset = assets.optJSONObject(i) ?: continue
                    val name = asset.optString("name")
                    val url = asset.optString("browser_download_url")
                    if (name.endsWith(".apk", true) && url.startsWith("https://github.com/") && asset.optLong("size") > 100000L) {
                        return ApkRelease(
                            version = release.optString("tag_name", release.optString("name")),
                            url = url,
                            name = release.stringOrEmpty("name"),
                            body = release.stringOrEmpty("body"),
                            publishedAt = release.stringOrEmpty("published_at"),
                            htmlUrl = release.stringOrEmpty("html_url"),
                            size = asset.optLong("size")
                        )
                    }
                }
            }
            error("Tidak ditemukan aset .apk valid untuk kanal ${normalizedChannel.uppercase()}.")
        } finally { conn.disconnect() }
    }

    // Kunci urutan versi: (mayor, minor, patch, peringkat, nomor prarilis). Rilis stabil berada di atas semua
    // prarilis dengan basis yang sama: 1.1-dev.8 < 1.1-dev.10 < 1.1-rc.1 < 1.1 < 1.1.1 < 1.2-dev.1
    private fun versionKey(tag: String): List<Int> {
        val text = tag.trim().removePrefix("v").removePrefix("V")
        val pre = Regex("[-.]?(dev|alpha|beta|rc|pre)[.-]?(\\d+)?", RegexOption.IGNORE_CASE).find(text)
        val base = if (pre != null) text.substring(0, pre.range.first) else text
        val numbers = Regex("\\d+").findAll(base).mapNotNull { it.value.toIntOrNull() }.toList()
        val rank = when (pre?.groupValues?.get(1)?.lowercase()) {
            null -> 4
            "alpha" -> 1
            "beta", "pre" -> 2
            "rc" -> 3
            else -> 0
        }
        val preNumber = pre?.groupValues?.get(2)?.toIntOrNull() ?: 0
        return listOf(numbers.getOrElse(0) { 0 }, numbers.getOrElse(1) { 0 }, numbers.getOrElse(2) { 0 }, rank, preNumber)
    }

    private fun compareVersions(a: String, b: String): Int {
        val x = versionKey(a)
        val y = versionKey(b)
        for (i in x.indices) {
            if (x[i] != y[i]) return x[i].compareTo(y[i])
        }
        return 0
    }

    private fun newer(latest: String, current: String): Boolean = compareVersions(latest, current) > 0

    private fun installedVersion(): String = packageManager.getPackageInfo(packageName, 0).versionName ?: "0"

    private fun openDownloadConnection(url: String, range: String?): HttpURLConnection {
        val conn = URL(url).openConnection() as HttpURLConnection
        conn.connectTimeout = 15000
        conn.readTimeout = 30000
        conn.instanceFollowRedirects = true
        conn.setRequestProperty("User-Agent", "IRA-ZTE-Live-Signal-Charts-Android")
        // Tanpa kompresi transparan agar Content-Length dan rentang byte (Range) akurat.
        conn.setRequestProperty("Accept-Encoding", "identity")
        if (range != null) conn.setRequestProperty("Range", range)
        return conn
    }

    // Unduh satu koneksi (cadangan bila server tidak mendukung Range atau unduhan paralel gagal).
    private fun downloadSingle(url: String, target: File, onProgress: (Long, Long) -> Unit) {
        val conn = openDownloadConnection(url, null)
        try {
            if (conn.responseCode !in 200..299) error("Unduhan gagal: HTTP ${conn.responseCode}")
            val total = (conn.getHeaderField("Content-Length")?.toLongOrNull() ?: -1L).coerceAtLeast(0L)
            var downloaded = 0L
            conn.inputStream.use { input ->
                target.outputStream().use { output ->
                    val buffer = ByteArray(256 * 1024)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        output.write(buffer, 0, count)
                        downloaded += count
                        onProgress(downloaded, total)
                    }
                }
            }
        } finally { conn.disconnect() }
    }

    // Mengunduh satu rentang byte dan menulisnya langsung ke posisi yang tepat di file tujuan.
    private fun fetchRange(url: String, start: Long, end: Long, channel: FileChannel, buffer: ByteArray, downloaded: AtomicLong) {
        val conn = openDownloadConnection(url, "bytes=$start-$end")
        var counted = 0L
        try {
            if (conn.responseCode != HttpURLConnection.HTTP_PARTIAL) error("Server tidak mendukung Range (HTTP ${conn.responseCode})")
            var position = start
            conn.inputStream.use { input ->
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (position + count > end + 1) error("Server mengirim data melebihi rentang yang diminta")
                    val chunk = ByteBuffer.wrap(buffer, 0, count)
                    var written = 0
                    while (chunk.hasRemaining()) {
                        written += channel.write(chunk, position + written)
                    }
                    position += count
                    counted += count
                    downloaded.addAndGet(count.toLong())
                }
            }
            if (position != end + 1) error("Rentang data tidak lengkap")
        } catch (e: Exception) {
            downloaded.addAndGet(-counted)
            throw e
        } finally { conn.disconnect() }
    }

    // CDN GitHub sering membatasi kecepatan per koneksi; beberapa koneksi paralel (HTTP Range) biasanya jauh lebih cepat.
    private fun downloadParallel(url: String, total: Long, target: File, onProgress: (Long, Long) -> Unit) {
        val blockSize = 4L * 1024 * 1024
        val blocks = ((total + blockSize - 1) / blockSize).toInt()
        val nextBlock = AtomicInteger(0)
        val downloaded = AtomicLong(0L)
        val failure = AtomicReference<Exception?>(null)

        RandomAccessFile(target, "rw").use { file ->
            file.setLength(total)
            val channel = file.channel
            val workers = (0 until minOf(4, blocks)).map {
                Thread {
                    val buffer = ByteArray(64 * 1024)
                    try {
                        while (failure.get() == null) {
                            val index = nextBlock.getAndIncrement()
                            if (index >= blocks) break
                            val start = index * blockSize
                            val end = minOf(start + blockSize, total) - 1
                            var attempt = 0
                            while (true) {
                                try {
                                    fetchRange(url, start, end, channel, buffer, downloaded)
                                    break
                                } catch (e: Exception) {
                                    attempt++
                                    if (attempt >= 3 || failure.get() != null) throw e
                                    Thread.sleep(500L * attempt)
                                }
                            }
                        }
                    } catch (e: Exception) {
                        failure.compareAndSet(null, e)
                    }
                }
            }
            workers.forEach { it.start() }
            while (workers.any { it.isAlive }) {
                onProgress(downloaded.get(), total)
                Thread.sleep(250)
            }
            workers.forEach { it.join() }
        }
        failure.get()?.let { throw it }
        if (downloaded.get() != total) error("Ukuran unduhan tidak sesuai")
        onProgress(total, total)
    }

    private fun downloadApk(url: String, target: File, onProgress: (Long, Long) -> Unit) {
        var total = -1L
        var finalUrl = url
        var ranged = false
        try {
            val probe = openDownloadConnection(url, "bytes=0-0")
            try {
                val code = probe.responseCode
                if (code == HttpURLConnection.HTTP_PARTIAL) {
                    total = probe.getHeaderField("Content-Range")?.substringAfterLast('/')?.toLongOrNull() ?: -1L
                    ranged = total > 0
                    finalUrl = probe.url.toString()
                }
            } finally { probe.disconnect() }
        } catch (e: Exception) {
            logError("apk_update", "download_probe", e, mapOf("url" to url), level = "warning")
            ranged = false
        }
        if (ranged && total >= 2L * 1024 * 1024) {
            try {
                downloadParallel(finalUrl, total, target, onProgress)
                return
            } catch (e: Exception) {
                logError("apk_update", "download_parallel", e, mapOf("url" to finalUrl, "total_bytes" to total), level = "warning")
                target.delete()
            }
        }
        downloadSingle(url, target, onProgress)
    }

    private fun installApk(release: ApkRelease) {
        val apk = File(cacheDir, "ira-zte-update.apk")
        val startedAt = System.nanoTime()
        var lastUpdateAt = startedAt
        downloadApk(release.url, apk) { downloaded, total ->
            val now = System.nanoTime()
            if (now - lastUpdateAt >= 300_000_000L || (total > 0 && downloaded >= total)) {
                val elapsed = (now - startedAt) / 1_000_000_000.0
                val speed = if (elapsed > 0) downloaded / elapsed else 0.0
                val eta = if (total > 0 && speed > 0) ((total - downloaded) / speed).toLong() else -1L
                val percent = if (total > 0) (downloaded * 100.0 / total).coerceIn(0.0, 100.0) else -1.0
                progress(percent, downloaded, total, speed.toLong(), eta)
                lastUpdateAt = now
            }
        }
        progress(100.0, apk.length(), apk.length(), 0L, 0L)
        if (apk.length() < 100000L) { apk.delete(); error("File APK tidak valid atau tidak lengkap.") }
            runOnUiThread {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
                    startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
                    status("APK diunduh. Izinkan pemasangan dari sumber ini, lalu coba lagi.")
                    downloadDone(false, "APK sudah diunduh. Izinkan pemasangan dari sumber ini di layar yang terbuka, lalu kembali ke aplikasi dan tekan Coba lagi.")
                    return@runOnUiThread
                }
                val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", apk)
                try {
                    startActivity(Intent(Intent.ACTION_VIEW).apply {
                        setDataAndType(uri, "application/vnd.android.package-archive")
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
                    })
                    status("APK siap dipasang. Ikuti konfirmasi Android.")
                    downloadDone(true, "Unduhan selesai. Ikuti layar pemasangan Android untuk menyelesaikan pembaruan.")
                } catch (e: Exception) {
                    logError("apk_update", "install", e)
                    status("Gagal membuka pemasang: ${e.localizedMessage}")
                    downloadDone(false, "Gagal membuka pemasang: ${e.localizedMessage ?: e.javaClass.simpleName}")
                }
            }
    }

    // Catatan error native; ikut diekspor lewat AndroidBridge.getErrorLog().
    private val errorLog = ErrorLog()

    // Speed test Ookla native (lihat OoklaSpeedTest.kt); dikendalikan halaman lewat AndroidBridge.
    private val speedTest by lazy { OoklaSpeedTest(errorLog) }

    private fun logError(source: String, operation: String, error: Throwable, details: Map<String, Any?> = emptyMap(), level: String = "error") {
        val name = error.javaClass.simpleName
        val message = error.message ?: ""
        errorLog.add(source, operation, "$name: $message", details + mapOf("exception" to name),
            dedupeKey = "$source:$operation:$name:${message.take(80)}", level = level)
    }

    // ---- Alamat router: cukup IPv4 (jalur /ubus tetap) ----------------------------------------------
    private val defaultRouterIp = "192.168.0.1"

    private fun parseRouterIp(value: String?): List<Int>? {
        var text = (value ?: "").trim()
        text = text.replace(Regex("^[A-Za-z][A-Za-z0-9+.-]*://"), "")   // buang http:// atau https://
        text = text.substringBefore('/').trim()                          // buang path: /ubus sudah tetap
        val parts = text.split(".")
        if (parts.size != 4) return null
        val numbers = ArrayList<Int>()
        for (part in parts) {
            if (!Regex("^(0|[1-9][0-9]{0,2})$").matches(part)) return null
            val number = part.toInt()
            if (number > 255) return null
            numbers.add(number)
        }
        return numbers
    }

    private fun normalizeRouterIp(value: String?): String? {
        val numbers = parseRouterIp(value) ?: return null
        val unusable = numbers.all { it == 0 } || numbers.all { it == 255 } || numbers[0] in 224..239
        return if (unusable) null else numbers.joinToString(".")
    }

    private fun routerIpError(value: String?): String {
        val text = (value ?: "").trim().replace(Regex("^[A-Za-z][A-Za-z0-9+.-]*://"), "").substringBefore('/').trim()
        return when {
            text.isEmpty() -> "Alamat IP tidak boleh kosong."
            text.contains(":") -> "Cukup alamat IP saja, tanpa port (jalur /ubus sudah tetap)."
            parseRouterIp(value) != null -> "Alamat IP ini tidak bisa dipakai sebagai alamat router."
            else -> "Format IP tidak valid. Contoh: 192.168.0.1"
        }
    }

    // Mode gelap/terang sistem berubah (uiMode ditangani sendiri lewat configChanges): beri tahu halaman agar
    // tema "Ikuti sistem" langsung menyesuaikan.
    override fun onConfigurationChanged(newConfig: android.content.res.Configuration) {
        super.onConfigurationChanged(newConfig)
        if (::webView.isInitialized) {
            webView.evaluateJavascript("window.onSystemThemeChanged && window.onSystemThemeChanged();", null)
        }
    }

    inner class RouterBridge {
        @JavascriptInterface
        fun getTktIdentityStatus(): String = try {
            TktIdentity.identityStatus(this@MainActivity).toString()
        } catch (error: Exception) {
            logError("tkt_identity", "read_identity_status", error)
            JSONObject().put("error", error.localizedMessage ?: "Identitas tidak tersedia.").toString()
        }

        @JavascriptInterface
        fun selectTktPublicIdentity() {
            runOnUiThread {
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "application/json"
                }
                startActivityForResult(intent, requestOpenIdentity)
            }
        }

        @JavascriptInterface
        fun exportTktPublicIdentity() {
            Thread {
                try {
                    val bytes = (TktIdentity.exportPublicIdentity(this@MainActivity).toString(2) + "\n").toByteArray(Charsets.UTF_8)
                    pendingTktExportBytes = bytes
                    val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "application/json"
                        putExtra(Intent.EXTRA_TITLE, "IRA-ZTE-TKT-Public-Identity.json")
                    }
                    runOnUiThread { startActivityForResult(intent, requestCreateIdentity) }
                } catch (error: Exception) {
                    logError("tkt_identity", "prepare_public_identity_export", error)
                    runOnUiThread {
                        webView.evaluateJavascript("window.onTktIdentityExport && window.onTktIdentityExport(false, ${JSONObject.quote(error.localizedMessage ?: "Gagal menyiapkan identitas.")});", null)
                    }
                }
            }.start()
        }

        @JavascriptInterface
        fun trustTktPublicIdentity(raw: String?): String = try {
            require(!raw.isNullOrBlank()) { "Data public identity wajib diisi." }
            val result = TktIdentity.trustPublicIdentity(this@MainActivity, raw)
            errorLog.add("tkt_identity", "publisher_trusted", "Public identity berhasil diverifikasi dan dipercaya.",
                mapOf("fingerprint" to result.optString("fingerprint"), "pinned" to result.optBoolean("pinned")), level = "success")
            result.put("success", true).toString()
        } catch (error: Exception) {
            logError("tkt_identity", "trust_public_identity", error)
            JSONObject().put("success", false).put("error", error.localizedMessage ?: "Identitas tidak valid.").toString()
        }

        @JavascriptInterface
        fun revokeTktPublicIdentity(fingerprint: String?): String = try {
            val removed = TktIdentity.revokeFingerprint(this@MainActivity, fingerprint.orEmpty())
            JSONObject().put("success", true).put("revoked", removed).toString()
        } catch (error: Exception) {
            logError("tkt_identity", "revoke_public_identity", error)
            JSONObject().put("success", false).put("error", error.localizedMessage ?: "Gagal mencabut identitas.").toString()
        }

        @JavascriptInterface
        fun exportTktBackup(password: String?, categoriesJson: String?) {
            Thread {
                try {
                    val categories = parseTktCategories(categoriesJson)
                    val bytes = AndroidTktBackup.create(this@MainActivity, password, categories)
                    pendingTktExportBytes = bytes
                    val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "application/octet-stream"
                        putExtra(Intent.EXTRA_TITLE, "IRA-ZTE-Backup-${SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())}.tkt")
                    }
                    runOnUiThread { startActivityForResult(intent, requestCreateTkt) }
                } catch (error: Exception) {
                    logError("backup", "export_prepare", error)
                    runOnUiThread {
                        webView.evaluateJavascript("window.onTktBackupExport && window.onTktBackupExport(false, ${JSONObject.quote(error.localizedMessage ?: "Gagal menyiapkan backup.")});", null)
                    }
                }
            }.start()
        }

        @JavascriptInterface
        fun getAutomaticTktBackupStatus(): String = try {
            AndroidTktBackup.automaticBackupStatus(this@MainActivity).toString()
        } catch (error: Exception) {
            logError("backup", "auto_backup_status", error)
            JSONObject().put("success", false).put("error", error.localizedMessage ?: "Status backup tidak tersedia.").toString()
        }

        @JavascriptInterface
        fun deleteAutomaticTktBackups(): String = try {
            AndroidTktBackup.deleteAutomaticBackups(this@MainActivity).toString()
        } catch (error: Exception) {
            logError("backup", "auto_backup_delete", error)
            JSONObject().put("success", false).put("error", error.localizedMessage ?: "Gagal menghapus backup otomatis.").toString()
        }

        @JavascriptInterface
        fun restoreLatestAutomaticTktBackup(mode: String?, categoriesJson: String?) {
            val selectedMode = if (mode.equals("replace", true)) "replace" else "merge"
            Thread {
                try {
                    val result = AndroidTktBackup.restoreLatestAutoBackup(this@MainActivity, selectedMode, parseTktCategories(categoriesJson))
                    errorLog.add("backup", "auto_restore_succeeded", "Backup otomatis terbaru berhasil dipulihkan.",
                        mapOf("mode" to selectedMode, "backup_file" to result.optString("backup_file"), "signature_status" to result.optString("signature_status")),
                        level = "success")
                    runOnUiThread {
                        webView.evaluateJavascript("window.onTktBackupRestore && window.onTktBackupRestore(true, ${JSONObject.quote("Backup otomatis terbaru berhasil dipulihkan.")});", null)
                        webView.evaluateJavascript("window.onAppResume && window.onAppResume();", null)
                    }
                } catch (error: Exception) {
                    logError("backup", "auto_restore_failed", error, mapOf("mode" to selectedMode))
                    runOnUiThread {
                        webView.evaluateJavascript("window.onTktBackupRestore && window.onTktBackupRestore(false, ${JSONObject.quote(error.localizedMessage ?: "Gagal memulihkan backup otomatis.")});", null)
                    }
                }
            }.start()
        }

        @JavascriptInterface
        fun confirmTktBackupRestore() {
            val bytes = pendingTktRestoreBytes
            val password = pendingTktRestorePassword
            val mode = pendingTktRestoreMode
            val categories = pendingTktRestoreCategories
            if (bytes == null) {
                webView.evaluateJavascript("window.onTktBackupRestore && window.onTktBackupRestore(false, 'Pilih dan validasi file backup terlebih dahulu.');", null)
                return
            }
            pendingTktRestoreBytes = null
            pendingTktRestorePassword = null
            Thread {
                try {
                    val result = AndroidTktBackup.restore(this@MainActivity, bytes, password, mode, categories)
                    errorLog.add("backup", "restore_succeeded", "Backup .tkt berhasil divalidasi dan dipulihkan.",
                        mapOf("mode" to mode, "restored_files" to result.optJSONArray("restored_files")?.length(),
                            "archive_id" to result.optString("archive_id"), "signature_status" to result.optString("signature_status"),
                            "signature_trusted" to result.optBoolean("signature_trusted")), level = "success")
                    runOnUiThread {
                        webView.evaluateJavascript("window.onTktBackupRestore && window.onTktBackupRestore(true, ${JSONObject.quote("Restore selesai. Data aplikasi berhasil dipulihkan.")});", null)
                        webView.evaluateJavascript("window.onTktBackupRestored && window.onTktBackupRestored();", null)
                    }
                } catch (error: Exception) {
                    logError("backup", "restore_failed", error, mapOf("mode" to mode))
                    runOnUiThread {
                        webView.evaluateJavascript("window.onTktBackupRestore && window.onTktBackupRestore(false, ${JSONObject.quote(error.localizedMessage ?: "Gagal memulihkan backup.")});", null)
                    }
                }
            }.start()
        }

        @JavascriptInterface
        fun importTktBackup(password: String?, mode: String?, categoriesJson: String?) {
            val selectedMode = if (mode.equals("replace", true)) "replace" else "merge"
            pendingTktImportPassword = password?.takeIf { it.isNotEmpty() }
            pendingTktImportMode = selectedMode
            pendingTktImportCategories = parseTktCategories(categoriesJson)
            runOnUiThread {
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                    putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/octet-stream", "application/zip", "application/x-tkt"))
                }
                startActivityForResult(intent, requestOpenTkt)
            }
        }

        // WebView melaporkan prefers-color-scheme menurut tema aplikasi (terang), jadi mode sistem dibaca di sini.
        @JavascriptInterface
        fun isSystemDarkMode(): Boolean {
            val mode = resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK
            return mode == android.content.res.Configuration.UI_MODE_NIGHT_YES
        }

        @JavascriptInterface
        fun checkForApkUpdate(channel: String?) {
            val selectedChannel = if (channel.equals("beta", true)) "beta" else "stable"
            Thread {
                try {
                    val release = latestApk(selectedChannel)
                    val current = installedVersion()
                    val isNewer = newer(release.version, current)
                    val label = selectedChannel.uppercase()
                    status(
                        if (isNewer) "Update $label tersedia: ${release.version} (terpasang: $current)."
                        else "Aplikasi sudah terbaru untuk kanal $label ($current). Release: ${release.version}."
                    )
                    updateResultToJs(JSONObject().apply {
                        put("update_available", isNewer)
                        put("current_version", current)
                        put("tag_name", release.version)
                        put("name", release.name)
                        put("body", release.body)
                        put("published_at", release.publishedAt)
                        put("html_url", release.htmlUrl)
                        put("channel", selectedChannel)
                        put("asset_size", release.size)
                        put("message", if (isNewer) "Update tersedia." else "Aplikasi sudah menggunakan versi terbaru untuk kanal $label.")
                    })
                } catch (e: Exception) {
                    logError("apk_update", "check", e, mapOf("channel" to selectedChannel))
                    val message = "Gagal memeriksa update: ${e.localizedMessage ?: "kesalahan jaringan"}"
                    status(message)
                    updateResultToJs(JSONObject().apply {
                        put("update_available", false)
                        put("error", message)
                    })
                }
            }.start()
        }

        @JavascriptInterface
        fun downloadAndInstallApk(channel: String?) {
            val selectedChannel = if (channel.equals("beta", true)) "beta" else "stable"
            Thread {
                try {
                    val release = latestApk(selectedChannel)
                    if (!newer(release.version, installedVersion())) {
                        val message = "Tidak ada APK ${selectedChannel.uppercase()} yang lebih baru."
                        status(message)
                        downloadDone(false, message)
                        return@Thread
                    }
                    installApk(release)
                } catch (e: Exception) {
                    logError("apk_update", "download", e, mapOf("channel" to selectedChannel))
                    val message = "Gagal mengunduh APK: ${e.localizedMessage ?: "kesalahan jaringan"}"
                    status(message)
                    downloadDone(false, message)
                }
            }.start()
        }

        private val historyFileLock = Any()

        private fun recoverPrivateBackup(name: String): File {
            val file = File(filesDir, name)
            val backup = File(filesDir, "$name.bak")
            if (!file.exists() && backup.isFile) {
                if (!backup.renameTo(file)) logError("storage", "recover_$name", IllegalStateException("Backup file tidak dapat dipulihkan."))
            }
            return file
        }

        private fun restorePrivateBackupOverCorrupt(name: String, file: File, backup: File): Boolean {
            val corrupt = File(filesDir, "$name.corrupt")
            if (corrupt.exists() && !corrupt.delete()) return false
            if (file.exists() && !file.renameTo(corrupt)) return false
            if (!backup.renameTo(file)) {
                if (corrupt.exists() && !file.exists()) corrupt.renameTo(file)
                return false
            }
            if (corrupt.exists()) corrupt.delete()
            return true
        }

        private fun atomicWritePrivateJson(name: String, bytes: ByteArray): Boolean {
            val file = File(filesDir, name)
            val temp = File(filesDir, "$name.tmp")
            val backup = File(filesDir, "$name.bak")
            FileOutputStream(temp).use { stream ->
                stream.write(bytes)
                stream.fd.sync()
            }
            if (file.exists()) {
                if (backup.exists() && !backup.delete()) { temp.delete(); return false }
                if (!file.renameTo(backup)) { temp.delete(); return false }
            }
            if (!temp.renameTo(file)) {
                temp.delete()
                if (backup.exists() && !file.exists()) backup.renameTo(file)
                return false
            }
            if (backup.exists()) backup.delete()
            return true
        }

        private fun readPrivateJson(name: String): String = synchronized(historyFileLock) {
            val file = recoverPrivateBackup(name)
            try {
                val primary = file.takeIf { it.isFile }?.readText(Charsets.UTF_8)
                if (!primary.isNullOrBlank()) {
                    JSONObject(primary)
                    return@synchronized primary
                }
                if (file.isFile) throw IllegalArgumentException("File JSON kosong.")
                val backup = File(filesDir, "$name.bak")
                if (backup.isFile) {
                    val recovered = backup.readText(Charsets.UTF_8)
                    JSONObject(recovered)
                    return@synchronized recovered
                }
                "{}"
            } catch (error: Exception) {
                val backup = File(filesDir, "$name.bak")
                try {
                    if (backup.isFile) {
                        val recovered = backup.readText(Charsets.UTF_8)
                        JSONObject(recovered)
                        val restored = restorePrivateBackupOverCorrupt(name, file, backup)
                        logError("storage", "read_recovered_$name", error, mapOf("recovery_available" to true, "restored_primary" to restored), "warning")
                        return@synchronized recovered
                    }
                } catch (_: Exception) {}
                logError("storage", "read_$name", error)
                JSONObject().put("_storage_read_error", error.javaClass.simpleName).put("file", name).toString()
            }
        }

        private fun savePrivateJson(name: String, json: String?, maxBytes: Int = 4 * 1024 * 1024): Boolean = synchronized(historyFileLock) {
            try {
                val raw = json?.takeIf { it.isNotBlank() && it.toByteArray(Charsets.UTF_8).size <= maxBytes }
                    ?: return@synchronized false
                val parsed = JSONObject(raw)
                val encoded = parsed.toString(2).toByteArray(Charsets.UTF_8)
                if (!atomicWritePrivateJson(name, encoded)) return@synchronized false
                true
            } catch (e: Exception) {
                logError("storage", "save_$name", e)
                false
            }
        }

        @JavascriptInterface fun getDeviceJson(): String = readPrivateJson("device.json")
        @JavascriptInterface fun saveDeviceJson(json: String?): Boolean = savePrivateJson("device.json", json)
        @JavascriptInterface fun getKeylogJson(): String = readPrivateJson("keylog.json")
        @JavascriptInterface fun saveKeylogJson(json: String?): Boolean = savePrivateJson("keylog.json", json)
        @JavascriptInterface fun getDataUsageJson(): String = readPrivateJson("data_usage.json")
        @JavascriptInterface fun saveDataUsageJson(json: String?): Boolean = savePrivateJson("data_usage.json", json)

        private val wanDiagnosticFields = setOf(
            "event", "timestamp", "reason", "trigger", "result", "status", "snapshot",
            "duration_ms", "started_at", "ended_at", "platform", "app_version",
            "session_state", "failure", "sequence"
        )
        private val wanSnapshotFields = setOf(
            "tower_connected", "wan_connected", "internet_ok", "connection", "tower",
            "internet", "network_type", "signalbar", "rsrp", "rssi", "rsrq", "sinr",
            "pci", "band", "interface", "wan_ip", "ipv4", "dns_reachable",
            "probe_status", "router_ip", "current_wan_status", "wan_active_band",
            "wan_active_channel", "wan_active_cell", "mwan_wanlan1_wan_ifname",
            "mwan_wanlan1_wan_ipaddr", "mwan_wanlan1_wan_netmask", "mwan_wanlan1_wan_gateway",
            "mwan_wanlan1_prefer_dns_auto", "mwan_wanlan1_standby_dns_auto",
            "mwan_wanlan1_status", "mwan_wanlan1_link_mode", "nr5g_rsrp", "nr5g_rssi",
            "nr5g_rsrq", "nr5g_snr", "nr5g_pci", "nr5g_cell_id"
        )

        @JavascriptInterface
        fun getWanDiagnosticsJson(): String = synchronized(historyFileLock) {
            val file = recoverPrivateBackup("wan_diagnostics.json")
            try {
                val data = if (file.isFile) JSONObject(file.readText(Charsets.UTF_8))
                    else JSONObject().put("schema_version", 1).put("events", JSONArray())
                if (data.optInt("schema_version") != 1 || data.optJSONArray("events") == null)
                    throw IllegalArgumentException("Skema wan_diagnostics.json tidak valid.")
                errorLog.add("wan_diagnostics", if (file.isFile) "read_loaded" else "read_missing",
                    "WAN diagnostic archive read.", mapOf(
                        "exists" to file.isFile,
                        "event_count" to (data.optJSONArray("events")?.length() ?: 0),
                        "size_bytes" to if (file.isFile) file.length() else 0L
                    ), level = "info")
                data.toString()
            } catch (e: Exception) {
                logError("wan_diagnostics", "read", e)
                JSONObject().put("schema_version", 1).put("events", JSONArray())
                    .put("read_error", e.javaClass.simpleName).toString()
            }
        }

        @JavascriptInterface
        fun appendWanDiagnosticEvent(raw: String?): Boolean = synchronized(historyFileLock) {
            try {
                val input = raw?.takeIf { it.isNotBlank() && it.toByteArray(Charsets.UTF_8).size <= 64 * 1024 }
                    ?: return@synchronized false
                val source = JSONObject(input)
                val event = JSONObject()
                for (key in wanDiagnosticFields) {
                    if (!source.has(key) || source.isNull(key)) continue
                    if (key == "snapshot" && source.optJSONObject(key) != null) {
                        val original = source.getJSONObject(key)
                        val snapshot = JSONObject()
                        for (safeKey in wanSnapshotFields) if (original.has(safeKey) && !original.isNull(safeKey)) {
                            val value = original.opt(safeKey)
                            if (value is String || value is Number || value is Boolean) snapshot.put(safeKey, value)
                        }
                        event.put("snapshot", snapshot)
                    } else {
                        val value = source.opt(key)
                        if (value is String || value is Number || value is Boolean) {
                            val safeValue = if (value is String) value.take(500)
                                .replace(Regex("(password|token|cookie|authorization|secret|api[_-]?key)(\\s*[=:]\\s*)[^,\\s&}]+", RegexOption.IGNORE_CASE), "$1$2[REDACTED]")
                                .replace(Regex("Bearer\\s+[A-Za-z0-9._~+/-]+=*", RegexOption.IGNORE_CASE), "Bearer [REDACTED]")
                                else value
                            event.put(key, safeValue)
                        }
                    }
                }
                if (!event.has("event")) event.put("event", "unknown")
                if (!event.has("timestamp")) event.put("timestamp", System.currentTimeMillis())
                val file = File(filesDir, "wan_diagnostics.json")
                val data = if (file.isFile) JSONObject(file.readText(Charsets.UTF_8))
                    else JSONObject().put("schema_version", 1).put("events", JSONArray())
                if (data.optInt("schema_version") != 1 || data.optJSONArray("events") == null)
                    throw IllegalArgumentException("Skema wan_diagnostics.json tidak valid.")
                val previous = data.getJSONArray("events")
                val events = JSONArray()
                for (i in (previous.length() - 1999).coerceAtLeast(0) until previous.length()) events.put(previous.get(i))
                events.put(event)
                val output = JSONObject().put("schema_version", 1)
                    .put("updated_at", System.currentTimeMillis()).put("events", events)
                val encoded = output.toString(2)
                if (encoded.toByteArray(Charsets.UTF_8).size > 5 * 1024 * 1024)
                    throw IllegalArgumentException("Ukuran wan_diagnostics.json melewati batas 5 MiB.")
                if (!savePrivateJson("wan_diagnostics.json", encoded, 5 * 1024 * 1024))
                    throw IllegalStateException("Penulisan wan_diagnostics.json gagal.")
                val verify = JSONObject(File(filesDir, "wan_diagnostics.json").readText(Charsets.UTF_8))
                if (verify.optJSONArray("events")?.length() != events.length())
                    throw IllegalStateException("Verifikasi baca-ulang wan_diagnostics.json gagal.")
                errorLog.add("wan_diagnostics", "append_verified", "WAN event tersimpan.", mapOf(
                    "event" to event.optString("event"), "event_count" to events.length(),
                    "size_bytes" to encoded.toByteArray(Charsets.UTF_8).size
                ))
                true
            } catch (e: Exception) {
                logError("wan_diagnostics", "append", e)
                false
            }
        }

        private val portablePreferenceKeys = setOf(
            "auto_update_check", "router_freq", "router_ping_freq", "router_theme",
            "suppress_internet_popup", "suppress_tower_popup", "update_channel",
            "update_hidden_series", "update_skipped_tag", "signal_history_paused",
            "quality_history_paused", "history_pointer_details_hidden", "usage_history_paused",
            "signal_history_paused_phase", "quality_history_paused_phase", "usage_history_paused_phase"
        )

        @JavascriptInterface fun getChartPreference(key: String?): String {
            val safeKey = key?.takeIf { it in portablePreferenceKeys } ?: return ""
            return settings.getString("chart_pref_$safeKey", "") ?: ""
        }

        @JavascriptInterface fun setChartPreference(key: String?, value: String?): Boolean {
            val safeKey = key?.takeIf { it in portablePreferenceKeys } ?: return false
            val safeValue = value.orEmpty().take(4096)
            return settings.edit().putString("chart_pref_$safeKey", safeValue).commit()
        }

        @JavascriptInterface
        fun getHistoryJson(): String = synchronized(historyFileLock) {
            runCatching {
                readPrivateJson("history.json")
            }.getOrDefault("{}")
        }

        @JavascriptInterface
        fun saveHistoryJson(json: String?): Boolean = synchronized(historyFileLock) {
            try {
                val raw = json?.takeIf { it.isNotBlank() && it.length <= 8 * 1024 * 1024 }
                    ?: return@synchronized false
                val data = JSONObject(raw)
                if (data.optJSONArray("signal_history") == null ||
                    data.optJSONObject("smart_signal_settings") == null ||
                    data.optJSONArray("daily_uptime_history") == null ||
                    (data.has("quality_score_history") && data.optJSONArray("quality_score_history") == null)) return@synchronized false
                val encoded = data.toString(2).toByteArray(Charsets.UTF_8)
                if (!atomicWritePrivateJson("history.json", encoded)) return@synchronized false
                true
            } catch (e: Exception) {
                logError("history", "save_history_json", e)
                false
            }
        }

        @JavascriptInterface
        fun exportDiagnosticLogs(json: String?) {
            Thread {
                try {
                    val rawReport = json?.takeIf { it.isNotBlank() } ?: error("Log kosong.")
                    val reportObject = JSONObject(rawReport)
                    reportObject.put("android_backend_errors", JSONArray(errorLog.snapshot()))
                    reportObject.put("android_persistent_diagnostics", PersistentAndroidDiagnostics.read(this@MainActivity))
                    val diagnosticFiles = JSONArray()
                    for (name in listOf("config.json", "history.json", "device.json", "keylog.json", "data_usage.json", "wan_diagnostics.json", "android_diagnostics.json")) {
                        val diagnosticFile = File(filesDir, name)
                        diagnosticFiles.put(JSONObject().put("file", name).put("exists", diagnosticFile.isFile)
                            .put("size_bytes", if (diagnosticFile.isFile) diagnosticFile.length() else JSONObject.NULL)
                            .put("modified_at", if (diagnosticFile.isFile) diagnosticFile.lastModified() else JSONObject.NULL))
                    }
                    reportObject.put("android_storage_files", diagnosticFiles)
                    reportObject.put("android_diagnostic_coverage", JSONObject()
                        .put("backend_errors_included", true).put("persistent_lifecycle_diagnostics_included", true)
                        .put("storage_file_status_included", true)
                        .put("wan_event_history_included", reportObject.has("wan_diagnostics"))
                        .put("note", "Sensitive credentials, cookies, passwords and session tokens are excluded."))
                    val report = reportObject.toString(2)
                    val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale("id", "ID")).apply {
                        timeZone = java.util.TimeZone.getTimeZone("Asia/Jakarta")
                    }.format(Date())
                    val fileName = "ira-zte-diagnostic-$stamp.json"
                    val file = File(cacheDir, fileName)
                    file.writeText(report, Charsets.UTF_8)
                    // Salinan permanen di Download/IRA ZTE (Android 10+).
                    val savedPath = saveToDownloads(fileName, report)
                    val uri = FileProvider.getUriForFile(this@MainActivity, "$packageName.fileprovider", file)
                    val share = Intent(Intent.ACTION_SEND).apply {
                        type = "application/json"
                        putExtra(Intent.EXTRA_STREAM, uri)
                        putExtra(Intent.EXTRA_SUBJECT, "IRA ZTE diagnostic log")
                        putExtra(Intent.EXTRA_TEXT, "Log diagnostik IRA ZTE. Periksa isi file sebelum membagikannya.")
                        clipData = ClipData.newUri(contentResolver, file.name, uri)
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    runOnUiThread {
                        val shared = try {
                            startActivity(Intent.createChooser(share, "Simpan atau bagikan log debug"))
                            true
                        } catch (e: Exception) {
                            false
                        }
                        when {
                            savedPath != null -> exportResult(true, "Log disimpan di $savedPath" + if (shared) ". Pilih aplikasi untuk membagikannya." else ".")
                            shared -> exportResult(true, "Pilih tujuan penyimpanan atau aplikasi untuk membagikan log.")
                            else -> {
                                errorLog.add("export", "export_diagnostic_logs", "Tidak bisa menyimpan atau membagikan log di perangkat ini.", dedupeKey = "export:no_target")
                                exportResult(false, "Tidak bisa menyimpan atau membagikan log di perangkat ini.")
                            }
                        }
                    }
                } catch (e: Exception) {
                    logError("export", "export_diagnostic_logs", e)
                    exportResult(false, "Gagal ekspor log: ${e.localizedMessage ?: e.javaClass.simpleName}")
                }
            }.start()
        }

        // Membuka tautan GitHub di peramban sistem (bukan di dalam WebView aplikasi).
        @JavascriptInterface
        fun openUrl(url: String?) {
            val target = url?.trim().orEmpty()
            if (!target.startsWith("https://github.com/")) return
            runOnUiThread {
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)))
                } catch (e: Exception) {
                    // Tidak ada peramban: abaikan.
                }
            }
        }

        @JavascriptInterface
        fun getAppVersion(): String = installedVersion()

        // ---- Ping: ICMP dengan cadangan jabat tangan TCP ----
        // Satu paket ICMP yang hilang tidak boleh langsung menjadi "timeout": sebagian jaringan/router membatasi ICMP
        // dan sebagian perangkat tidak mendukung opsi ping tertentu. Urutan: ICMP -> ICMP ulang -> TCP connect
        // (waktu jabat tangan TCP setara RTT). Bila ICMP gagal terus padahal TCP berhasil, ICMP dilewati sementara.
        @Volatile private var icmpFailStreak = 0
        @Volatile private var icmpDisabledUntil = 0L

        private fun pingTargetOrNull(host: String?): String? {
            val target = host?.trim().orEmpty()
            if (target.isEmpty() || target.length > 253 || target.startsWith("-") ||
                !target.matches(Regex("[A-Za-z0-9.-]+"))) return null
            return target
        }

        private fun icmpPingMs(target: String, waitSeconds: Int): Double? {
            return try {
                val process = ProcessBuilder("ping", "-c", "1", "-W", waitSeconds.toString(), target)
                    .redirectErrorStream(true).start()
                val output = process.inputStream.bufferedReader().use { it.readText() }
                val exitCode = process.waitFor()
                if (exitCode != 0) {
                    errorLog.add("ping", "ping_icmp", "Ping ICMP $target gagal (kode keluar $exitCode)",
                        mapOf("host" to target, "exit_code" to exitCode, "output" to output.take(300)),
                        dedupeKey = "ping:icmp:$target:$exitCode", level = "warning")
                    null
                } else Regex("time[=<]\\s*([0-9.]+)").find(output)?.groupValues?.get(1)?.toDoubleOrNull() ?: 0.5
            } catch (e: Exception) {
                logError("ping", "ping_icmp", e, mapOf("host" to target), level = "warning")
                null
            }
        }

        private fun tcpPingMs(target: String, port: Int, timeoutMs: Int): Double? {
            return try {
                val address = java.net.InetAddress.getByName(target)   // DNS tidak dihitung sebagai latensi
                val started = System.nanoTime()
                java.net.Socket().use { socket -> socket.connect(java.net.InetSocketAddress(address, port), timeoutMs) }
                (System.nanoTime() - started) / 1_000_000.0
            } catch (e: Exception) {
                null
            }
        }

        // Mengembalikan latensi dalam ms, atau -1.0 bila semua cara gagal.
        private fun measureLatencyMs(target: String): Double {
            val now = System.currentTimeMillis()
            if (now >= icmpDisabledUntil) {
                icmpPingMs(target, 1)?.let { icmpFailStreak = 0; return it }
                icmpPingMs(target, 1)?.let { icmpFailStreak = 0; return it }   // satu paket hilang bukan berarti timeout
            }
            for (port in intArrayOf(443, 80)) {
                val value = tcpPingMs(target, port, 1500) ?: continue
                if (now >= icmpDisabledUntil) {
                    icmpFailStreak++
                    if (icmpFailStreak >= 3) {
                        icmpDisabledUntil = now + 5 * 60_000L
                        errorLog.add("ping", "icmp_disabled", "ICMP gagal berturut-turut tetapi TCP berhasil; ping memakai TCP selama 5 menit",
                            mapOf("host" to target, "port" to port), dedupeKey = "ping:icmp_disabled", level = "warning")
                    }
                }
                return value
            }
            return -1.0
        }

        // Ping di thread latar; hasil dikirim ke window.onPingResult(id, nilai) tanpa memblokir UI.
        @JavascriptInterface
        fun pingHostAsync(id: Int, host: String?) {
            Thread {
                val target = pingTargetOrNull(host)
                val ms = if (target == null) -1.0 else measureLatencyMs(target)
                val value = if (ms < 0) -1.0 else Math.round(ms * 10) / 10.0
                val script = "window.onPingResult && window.onPingResult($id, $value);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        @JavascriptInterface
        fun pingHost(host: String?): Int {
            val target = pingTargetOrNull(host) ?: return -1
            val ms = measureLatencyMs(target)
            return if (ms < 0) -1 else Math.max(1, Math.round(ms).toInt())
        }

        // Cek internet di-cache dan diperbarui di thread latar agar pengambilan data router tidak ikut menunggu
        // (sebelumnya tiap polling menahan thread JavaScript hingga beberapa detik: grafik tersendat).
        @Volatile private var internetOk = false
        @Volatile private var internetFailStreak = 0
        @Volatile private var internetCheckedAt = 0L
        @Volatile private var internetProbed = false
        private val internetChecking = AtomicBoolean(false)
        private val routerFetchBusy = AtomicBoolean(false)

        private fun probeInternet() {
            val ok = checkInternet()
            if (ok) {
                internetFailStreak = 0
                internetOk = true
            } else {
                // Dua kegagalan berturut-turut baru dinyatakan putus (anti alarm palsu).
                internetFailStreak++
                if (internetFailStreak >= 2 || !internetProbed) internetOk = false
            }
            internetProbed = true
            internetCheckedAt = System.currentTimeMillis()
            internetChecking.set(false)
        }

        private fun internetState(): Boolean {
            val stale = System.currentTimeMillis() - internetCheckedAt >= 2000L
            if (stale && internetChecking.compareAndSet(false, true)) {
                if (!internetProbed) probeInternet() else Thread { probeInternet() }.start()
            }
            return internetOk
        }

        @JavascriptInterface
        fun getErrorLog(): String {
            val combined = JSONArray(errorLog.snapshot())
            val persistent = PersistentAndroidDiagnostics.read(this@MainActivity)
            for (index in 0 until persistent.length()) combined.put(persistent.get(index))
            while (combined.length() > 400) combined.remove(0)
            return combined.toString()
        }

        // ---- Speed test Ookla (native; hasil dibaca halaman dengan polling getSpeedTestStatus) ----
        @JavascriptInterface
        fun startSpeedTest(): String = speedTest.start()

        @JavascriptInterface
        fun getSpeedTestStatus(): String = speedTest.status()

        @JavascriptInterface
        fun cancelSpeedTest(): String = speedTest.cancel()

        // ---- Login router dan kredensial terenkripsi Android Keystore -------------------------------
        private val settings by lazy { getSharedPreferences("ira_settings", android.content.Context.MODE_PRIVATE) }
        private val routerKeyAlias = "ira_router_credentials_v1"
        @Volatile private var routerSessionToken: String? = null
        @Volatile private var routerSessionExpiry = 0L
        @Volatile private var routerRefreshPassword: String? = null
        private val routerRefreshLock = Any()
        private val unsupportedRouterMethods = java.util.Collections.synchronizedSet(mutableSetOf<String>())
        @Volatile private var routerWebToken: String? = null

        private fun credentialKey(): SecretKey {
            val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            (store.getKey(routerKeyAlias, null) as? SecretKey)?.let { return it }
            val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
            generator.init(KeyGenParameterSpec.Builder(
                routerKeyAlias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            ).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .setKeySize(256)
                .build())
            return generator.generateKey()
        }

        private fun saveRouterPassword(password: String): Boolean {
            return try {
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                cipher.init(Cipher.ENCRYPT_MODE, credentialKey())
                val encrypted = cipher.doFinal(password.toByteArray(Charsets.UTF_8))
                val iv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP)
                val ciphertext = Base64.encodeToString(encrypted, Base64.NO_WRAP)
                settings.edit().putString("router_password_iv", iv)
                    .putString("router_password_ciphertext", ciphertext).apply()
                true
            } catch (e: Exception) {
                logError("router_login", "save_credentials", e)
                false
            }
        }

        private fun loadRouterPassword(): String? {
            return try {
                val ivText = settings.getString("router_password_iv", null) ?: return null
                val cipherText = settings.getString("router_password_ciphertext", null) ?: return null
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                cipher.init(Cipher.DECRYPT_MODE, credentialKey(),
                    GCMParameterSpec(128, Base64.decode(ivText, Base64.NO_WRAP)))
                String(cipher.doFinal(Base64.decode(cipherText, Base64.NO_WRAP)), Charsets.UTF_8)
            } catch (e: Exception) {
                logError("router_login", "decrypt_credentials", e)
                clearRouterCredentials()
                null
            }
        }

        private fun clearRouterCredentials() {
            settings.edit().remove("router_password_iv").remove("router_password_ciphertext")
                .putBoolean("router_remember_password", false)
                .putBoolean("router_auto_login", false).apply()
        }

        private fun ubusHeaders(ip: String, tag: String) = mapOf(
            "Content-Type" to "application/json",
            "Referer" to "http://$ip/index.html",
            "Origin" to "http://$ip",
            "User-Agent" to "Mozilla/5.0 (Linux; Android 17) AppleWebKit/537.36 Chrome/159.0.0.0 Mobile Safari/537.36",
            "z-mode" to "0", "z-tag" to tag, "X-Requested-With" to "XMLHttpRequest"
        )

        private fun ubusPost(ip: String, tag: String, payload: JSONArray, timeoutMs: Int = 8000): JSONArray {
            val connection = (URL("http://$ip/ubus/?t=${System.currentTimeMillis()}").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = timeoutMs
                readTimeout = timeoutMs
                doOutput = true
                ubusHeaders(ip, tag).forEach { (key, value) -> setRequestProperty(key, value) }
                routerWebToken?.takeIf { it.isNotBlank() }?.let {
                    setRequestProperty("Cookie", "webtoken=\"$it\"")
                }
            }
            try {
                connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
                connection.getHeaderFields()["Set-Cookie"].orEmpty().forEach { header ->
                    val match = Regex("(?:^|[,;]\\s*)webtoken=\"?([^\",;]+)\"?", RegexOption.IGNORE_CASE).find(header)
                    if (match != null) routerWebToken = match.groupValues[1]
                }
                val stream = if (connection.responseCode in 200..299) connection.inputStream else connection.errorStream
                val body = stream?.bufferedReader()?.use { it.readText() } ?: "[]"
                return JSONArray(body)
            } finally { connection.disconnect() }
        }

        private fun ubusObject(item: JSONObject?): JSONObject? =
            item?.optJSONArray("result")?.optJSONObject(1)

        private fun authenticateRouter(password: String): JSONObject {
            if (password.isEmpty()) return JSONObject().put("success", false).put("error", "Password wajib diisi.")
            val ip = routerIp()
            val zero = "00000000000000000000000000000000"
            try {
                val saltReply = ubusPost(ip, "web_login_info", JSONArray().put(JSONObject()
                    .put("jsonrpc", "2.0").put("id", 1).put("method", "call")
                    .put("params", JSONArray().put(zero).put("zwrt_web").put("web_login_info").put(JSONObject()))))
                val saltObject = ubusObject(saltReply.optJSONObject(0))
                val salt = saltObject?.optString("zte_web_sault").orEmpty()
                if (salt.isEmpty()) return JSONObject().put("success", false)
                    .put("error", "Router tidak mengembalikan salt login (zte_web_sault).")
                val first = java.security.MessageDigest.getInstance("SHA-256")
                    .digest(password.toByteArray(Charsets.UTF_8)).joinToString("") { "%02X".format(it.toInt() and 0xFF) }
                val hash = java.security.MessageDigest.getInstance("SHA-256")
                    .digest((first + salt).toByteArray(Charsets.UTF_8)).joinToString("") { "%02X".format(it) }
                val loginReply = ubusPost(ip, "web_login", JSONArray().put(JSONObject()
                    .put("jsonrpc", "2.0").put("id", 2).put("method", "call")
                    .put("params", JSONArray().put(zero).put("zwrt_web").put("web_login")
                        .put(JSONObject().put("username", "admin").put("password", hash)))))
                val loginObject = ubusObject(loginReply.optJSONObject(0))
                val token = loginObject?.optString("ubus_rpc_session").orEmpty()
                if (loginObject == null || loginObject.optInt("result", -1) != 0 || token.isEmpty()) {
                    return JSONObject().put("success", false)
                        .put("error", "Login ditolak router. Cek username/password atau status akun.")
                        .put("lock_left", saltObject?.optInt("login_fail_lock_lefttime", 0) ?: 0)
                }
                val reportedTimeout = loginObject.optLong("timeout", 300L)
                // Session timeout is a duration in seconds, not a Unix timestamp.
                val timeout = if (reportedTimeout in 60L..86400L) reportedTimeout.toInt() else 300
                routerSessionToken = token
                routerSessionExpiry = System.currentTimeMillis() + timeout * 1000L
                routerRefreshPassword = password
                return JSONObject().put("success", true).put("timeout", timeout)
            } catch (e: Exception) {
                logError("router_login", "authenticate", e, mapOf("router_ip" to ip))
                return JSONObject().put("success", false)
                    .put("error", "${e.javaClass.simpleName}: ${e.localizedMessage ?: "kesalahan jaringan"}")
            }
        }

        @JavascriptInterface
        fun getRouterCredentialOptions(): String = JSONObject()
            .put("remember_password", settings.getBoolean("router_remember_password", false))
            .put("auto_login", settings.getBoolean("router_auto_login", false))
            .toString()

        @JavascriptInterface
        fun saveRouterCredentials(password: String?, remember: Boolean, autoLogin: Boolean): String {
            if (autoLogin && !remember) return JSONObject().put("success", false)
                .put("error", "Auto Login memerlukan Remember Password.").toString()
            if (remember) {
                val secret = password.orEmpty()
                val hasStored = !settings.getString("router_password_ciphertext", null).isNullOrEmpty()
                if (secret.isNotEmpty() && !saveRouterPassword(secret)) {
                    return JSONObject().put("success", false)
                        .put("error", "Password gagal disimpan secara terenkripsi.").toString()
                }
                if (secret.isEmpty() && !hasStored) {
                    return JSONObject().put("success", false)
                        .put("error", "Masukkan password router terlebih dahulu.").toString()
                }
                settings.edit().putBoolean("router_remember_password", true)
                    .putBoolean("router_auto_login", autoLogin).apply()
            } else clearRouterCredentials()
            return JSONObject().put("success", true).toString()
        }

        @JavascriptInterface
        fun setRouterCredentialOptions(remember: Boolean, autoLogin: Boolean): String {
            if (autoLogin && !remember) return JSONObject().put("success", false)
                .put("error", "Auto Login memerlukan Remember Password.").toString()
            if (remember && settings.getString("router_password_ciphertext", null).isNullOrEmpty()) {
                return JSONObject().put("success", false)
                    .put("error", "Login ulang dan aktifkan Remember Password untuk menyimpan password.").toString()
            }
            settings.edit().putBoolean("router_remember_password", remember)
                .putBoolean("router_auto_login", autoLogin).apply()
            if (!remember) clearRouterCredentials()
            return JSONObject().put("success", true).toString()
        }

        @JavascriptInterface
        fun loginRouterAsync(id: Int, password: String?, remember: Boolean, autoLogin: Boolean) {
            Thread {
                val secret = password.orEmpty()
                val result = authenticateRouter(secret)
                if (result.optBoolean("success")) {
                    if (remember) {
                        val saved = saveRouterPassword(secret)
                        settings.edit().putBoolean("router_remember_password", saved)
                            .putBoolean("router_auto_login", saved && autoLogin).apply()
                        if (!saved) result.put("warning", "Login berhasil, tetapi password tidak dapat disimpan secara aman.")
                    } else {
                        clearRouterCredentials()
                    }
                }
                val script = "window.onRouterLoginResult && window.onRouterLoginResult($id, $result);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        @JavascriptInterface
        fun autoLoginRouterAsync(id: Int) {
            Thread {
                val result = if (!settings.getBoolean("router_auto_login", false)) {
                    JSONObject().put("success", false).put("skipped", true)
                } else {
                    val password = loadRouterPassword()
                    if (password.isNullOrEmpty()) JSONObject().put("success", false)
                        .put("error", "Password tersimpan tidak dapat dibaca. Login ulang diperlukan.")
                    else authenticateRouter(password)
                }
                val script = "window.onRouterAutoLoginResult && window.onRouterAutoLoginResult($id, $result);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        @JavascriptInterface
        fun autoLoginRouterForRecoveryAsync(id: Int) {
            Thread {
                val result = if (!settings.getBoolean("router_auto_login", false) ||
                    !settings.getBoolean("router_remember_password", false)) {
                    JSONObject().put("success", false).put("skipped", true)
                        .put("error", "Auto Login atau Remember Password nonaktif.")
                } else {
                    val password = loadRouterPassword()
                    if (password.isNullOrEmpty()) JSONObject().put("success", false)
                        .put("error", "Password tersimpan tidak dapat dibaca.")
                    else authenticateRouter(password)
                }
                val script = "window.onWanRecoveryAutoLoginResult && window.onWanRecoveryAutoLoginResult($id, $result);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        @JavascriptInterface
        fun refreshRouterSessionAsync(id: Int) {
            Thread {
                val result = synchronized(routerRefreshLock) {
                    val remaining = ((routerSessionExpiry - System.currentTimeMillis()) / 1000L).toInt()
                    if (!routerSessionToken.isNullOrEmpty() && remaining > 30) {
                        // Another queued refresh already renewed the same session; reuse its expiry.
                        JSONObject().put("success", true).put("timeout", remaining)
                    } else {
                        val password = routerRefreshPassword
                        if (password.isNullOrEmpty()) JSONObject().put("success", false)
                            .put("error", "Password sesi sementara tidak tersedia. Login ulang diperlukan.")
                        else authenticateRouter(password)
                    }
                }
                val script = "window.onRouterSessionRefreshResult && window.onRouterSessionRefreshResult($id, $result);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        @JavascriptInterface
        fun clearRouterRefreshPassword() { routerRefreshPassword = null }

        @JavascriptInterface
        fun logRouterSessionEvent(event: String?, timeoutSeconds: Int, trigger: String?) {
            val name = event.orEmpty()
            val allowed = setOf("login_success", "auto_login_success", "auto_login_failed",
                "auto_login_skipped", "refresh_started", "refresh_success", "refresh_failed", "session_expired")
            if (name !in allowed) return
            val details = linkedMapOf<String, Any?>()
            if (name == "login_success" || name == "auto_login_success" || name == "refresh_success") {
                val timeout = timeoutSeconds.coerceIn(0, 86400)
                if (timeout > 0) {
                    details["timeout_seconds"] = timeout
                    details["expires_at"] = formatLocalAndWib(Date(System.currentTimeMillis() + timeout * 1000L))
                }
            }
            if (trigger in setOf("manual", "auto", "active")) details["trigger"] = trigger
            errorLog.add("router_session", name, "Router session lifecycle event.", details,
                level = if (name == "refresh_failed" || name == "session_expired") "warning" else "info")
        }

        @JavascriptInterface
        fun clearRouterLogin() {
            routerRefreshPassword = null
            routerSessionToken = null
            routerSessionExpiry = 0L
            clearRouterCredentials()
        }

        private fun routerIp(): String =
            normalizeRouterIp(settings.getString("router_ip", null) ?: defaultRouterIp) ?: defaultRouterIp

        @JavascriptInterface
        fun getStorageDiagnostics(): String {
            val names = listOf("history.json", "data_usage.json", "device.json", "keylog.json",
                "wan_diagnostics.json")
            val files = JSONArray()
            names.forEach { name ->
                val file = File(filesDir, name)
                files.put(JSONObject().put("name", name).put("path", file.absolutePath)
                    .put("exists", file.isFile).put("size_bytes", if (file.isFile) file.length() else 0L))
            }
            val preferencesFile = File(applicationInfo.dataDir, "shared_prefs/ira_settings.xml")
            files.put(JSONObject().put("name", "ira_settings.xml").put("path", preferencesFile.absolutePath)
                .put("exists", preferencesFile.isFile)
                .put("size_bytes", if (preferencesFile.isFile) preferencesFile.length() else 0L))
            val issues = JSONArray()
            val rawIp = settings.getString("router_ip", null)
            val remember = settings.getBoolean("router_remember_password", false)
            val autoLogin = settings.getBoolean("router_auto_login", false)
            val hasEncryptedPassword = !settings.getString("router_password_ciphertext", null).isNullOrEmpty()
            if (rawIp != null && normalizeRouterIp(rawIp) == null) issues.put("Alamat IP router tidak valid.")
            if (remember && !hasEncryptedPassword) issues.put("Remember Password tidak memiliki kredensial terenkripsi.")
            if (autoLogin && !remember) issues.put("Auto Login aktif tanpa Remember Password.")
            val configuration = JSONObject().put("valid", issues.length() == 0).put("issues", issues)
            errorLog.add("storage", "diagnostics_completed",
                "Metadata penyimpanan dan struktur preferensi diperiksa.",
                mapOf("file_count" to files.length(), "configuration_valid" to (issues.length() == 0),
                    "configuration_issue_count" to issues.length()),
                level = if (issues.length() == 0) "info" else "warning")
            return JSONObject().put("success", true).put("files", files)
                .put("configuration", configuration).toString()
        }

        @JavascriptInterface
        fun resetAllSettings(): String {
            return try {
                routerRefreshPassword = null
                routerSessionToken = null
                routerSessionExpiry = 0L
                routerWebToken = null
                unsupportedRouterMethods.clear()
                if (!settings.edit().clear().commit()) throw IllegalStateException("Penyimpanan preferensi gagal diperbarui.")
                val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
                if (store.containsAlias(routerKeyAlias)) store.deleteEntry(routerKeyAlias)
                errorLog.add("settings", "reset_all_succeeded",
                    "Preferensi, konfigurasi router, dan kredensial tersimpan direset; data historis dan backup dipertahankan.",
                    mapOf("preserved_files" to listOf("history.json", "data_usage.json", "device.json",
                        "keylog.json", "wan_diagnostics.json", "backups")), level = "success")
                JSONObject().put("success", true).put("router_ip", defaultRouterIp).put("preserved", true).toString()
            } catch (e: Exception) {
                logError("settings", "reset_all_failed", e)
                JSONObject().put("success", false)
                    .put("error", "Reset pengaturan gagal: ${e.javaClass.simpleName}").toString()
            }
        }

        @JavascriptInterface
        fun getRouterConfig(): String = JSONObject()
            .put("ip", routerIp())
            .put("configured", settings.getBoolean("router_ip_confirmed", false))
            .put("default", defaultRouterIp)
            .toString()

        @JavascriptInterface
        fun setRouterIp(ip: String?): String {
            val normalized = normalizeRouterIp(ip)
            if (normalized == null) {
                val message = routerIpError(ip)
                errorLog.add("router_config", "set_router_ip", message, mapOf("ip" to ip), dedupeKey = "router_config:set:$message:$ip")
                return JSONObject().put("success", false).put("error", message).toString()
            }
            val previousIp = routerIp()
            settings.edit().putString("router_ip", normalized).putBoolean("router_ip_confirmed", true).apply()
            if (normalized != previousIp) {
                routerSessionToken = null
                routerSessionExpiry = 0L
                routerRefreshPassword = null
                unsupportedRouterMethods.clear()
                routerWebToken = null
            }
            return JSONObject().put("success", true).put("ip", normalized).put("configured", true).toString()
        }

        // Uji koneksi di thread latar; hasil dikirim ke window.onRouterTest(id, hasil).
        @JavascriptInterface
        fun testRouterConnection(id: Int, ip: String?) {
            Thread {
                val result = JSONObject()
                val target = if (ip.isNullOrBlank()) routerIp() else normalizeRouterIp(ip)
                if (target == null) {
                    result.put("success", false).put("ip", JSONObject.NULL).put("error", routerIpError(ip))
                } else {
                    val notZte = "$target dapat dihubungi, tetapi balasannya bukan dari router ZTE yang didukung."
                    val started = System.currentTimeMillis()
                    try {
                        val telemetry = requestRouter(target, 3000)
                        val elapsed = System.currentTimeMillis() - started
                        if (telemetry != null && telemetry.length() > 0) {
                            result.put("success", true).put("ip", target).put("message", "Router terhubung ($target, $elapsed ms).")
                        } else {
                            result.put("success", false).put("ip", target).put("reachable", true).put("error", notZte)
                        }
                    } catch (e: org.json.JSONException) {
                        logError("router_config", "test_connection", e, mapOf("router_ip" to target, "note" to "balasan bukan JSON zte_nwinfo_api"))
                        result.put("success", false).put("ip", target).put("reachable", true).put("error", notZte)
                    } catch (e: Exception) {
                        logError("router_config", "test_connection", e, mapOf("router_ip" to target, "timeout_ms" to 3000))
                        result.put("success", false).put("ip", target)
                            .put("error", "Router tidak bisa dihubungi di $target. Periksa alamat IP dan koneksi ke router.")
                    }
                }
                val script = "window.onRouterTest && window.onRouterTest($id, $result);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        // Memanggil zte_nwinfo_api di router. Melempar IOException bila tak terjangkau, JSONException bila bukan JSON.
        private fun requestRouter(ip: String, timeoutMs: Int): JSONObject? {
            val zero = "00000000000000000000000000000000"
            val publicCalls = listOf(
                Triple(1, "zwrt_router.api", "router_get_status_no_auth"),
                Triple(2, "zwrt_zte_mdm.api", "get_sim_info_before"),
                Triple(3, "zte_nwinfo_api", "nwinfo_get_netinfo")
            )
            val publicPayload = JSONArray()
            publicCalls.forEach { (id, service, method) ->
                publicPayload.put(JSONObject().put("jsonrpc", "2.0").put("id", id).put("method", "call")
                    .put("params", JSONArray().put(zero).put(service).put(method).put(JSONObject())))
            }
            val merged = JSONObject()
            val responseMap = JSONObject()
            val publicReply = ubusPost(ip, "nwinfo_get_netinfo", publicPayload, timeoutMs)
            for (index in 0 until publicReply.length()) {
                val item = publicReply.optJSONObject(index) ?: continue
                val obj = ubusObject(item)
                if (obj != null) {
                    val id = item.optInt("id")
                    val method = publicCalls.firstOrNull { it.first == id }?.let { "${it.second}.${it.third}" } ?: "unknown"
                    responseMap.put(method, obj)
                    val keys = obj.keys()
                    while (keys.hasNext()) { val key = keys.next(); merged.put(key, obj.opt(key)) }
                }
            }

            val token = routerSessionToken.takeIf { System.currentTimeMillis() < routerSessionExpiry }
            if (token != null) {
                val calls = listOf(
                    Triple(101, "zwrt_router.api", "router_get_wan_mode_para"),
                    Triple(102, "zwrt_router.api", "router_get_status"),
                    Triple(103, "zwrt_data", "get_wwandst_monthlimit"),
                    Triple(104, "zwrt_data", "get_wwandst"),
                    Triple(105, "zwrt_zte_mdm.api", "get_sim_info"),
                    Triple(106, "zte_nwinfo_api", "nwinfo_get_netinfo"),
                    Triple(107, "zwrt_wms", "zwrt_get_wms_nvitems"),
                    Triple(108, "zwrt_wms", "zwrt_wms_get_wms_capacity"),
                    Triple(109, "zwrt_router.api", "router_get_user_list_num"),
                    Triple(110, "zwrt_led", "get_nightmode_state"),
                    Triple(111, "zwrt_zte_dm", "get_update_info"),
                    Triple(112, "zwrt_wlan", "report"),
                    Triple(113, "zwrt_web", "web_privacy_read_flag_get"),
                    Triple(114, "zwrt_data", "get_wwaniface"),
                    Triple(115, "uci", "get"),
                    Triple(116, "zwrt_router.api", "router_wireless_access_list"),
                    Triple(117, "zwrt_router.api", "router_get_modified_lan_hostname"),
                    Triple(118, "zwrt_router.api", "router_offline_list")
                )
                val params = mapOf(
                    103 to JSONObject().put("source_module", "web").put("cid", 1),
                    104 to JSONObject().put("source_module", "web").put("cid", 1).put("type", 4),
                    114 to JSONObject().put("source_module", "web").put("cid", 1).put("connect_status", ""),
                    115 to JSONObject().put("config", "zte_nwinfo").put("section", "ant_ext_inter_state"),
                    116 to JSONObject().put("start_id", 1).put("end_id", 64),
                    117 to JSONObject(),
                    118 to JSONObject().put("start_id", 1).put("end_id", 64)
                )
                val authPayload = JSONArray()
                val activeCalls = calls.filterNot { "${it.second}.${it.third}" in unsupportedRouterMethods }
                activeCalls.forEach { (id, service, method) ->
                    authPayload.put(JSONObject().put("jsonrpc", "2.0").put("id", id).put("method", "call")
                        .put("params", JSONArray().put(token).put(service).put(method).put(params[id] ?: JSONObject())))
                }
                val authReply = ubusPost(ip, "router_get_status", authPayload, timeoutMs.coerceAtLeast(8000))
                for (index in 0 until authReply.length()) {
                    val response = authReply.optJSONObject(index) ?: continue
                    val obj = ubusObject(response)
                    if (obj != null) {
                        val id = response.optInt("id")
                        val method = calls.firstOrNull { it.first == id }?.let { "${it.second}.${it.third}" } ?: "unknown"
                        responseMap.put(method, obj)
                        val keys = obj.keys()
                        while (keys.hasNext()) { val key = keys.next(); merged.put(key, obj.opt(key)) }
                    } else if (response.has("error")) {
                        val error = response.optJSONObject("error")
                        if (error != null) {
                            val message = error.optString("message").lowercase(Locale.ROOT)
                            val methodLabel = calls.firstOrNull { it.first == response.optInt("id") }
                                ?.let { "${it.second}.${it.third}" }
                            if (error.optInt("code") == -32000 && message.contains("object not found")) {
                                methodLabel?.let { unsupportedRouterMethods.add(it) }
                            }
                            val invalidSession = listOf(
                                "invalid session", "session expired", "session is expired",
                                "session not found", "invalid token", "token expired",
                                "authentication required", "not authenticated"
                            ).any { message.contains(it) }
                            if (invalidSession) {
                                routerSessionToken = null
                                routerSessionExpiry = 0L
                            }
                        }
                    }
                }
            } else {
                routerSessionToken = null
                routerSessionExpiry = 0L
            }
            // Keep same-named UCI fields separate for the 2.4 GHz and 5 GHz radios.
            try {
                val radioPayload = JSONArray()
                    .put(JSONObject().put("jsonrpc", "2.0").put("id", 120).put("method", "call")
                        .put("params", JSONArray().put(token).put("zwrt_wlan").put("wlan_uci_get_section")
                            .put(JSONObject().put("section", "radio2"))))
                    .put(JSONObject().put("jsonrpc", "2.0").put("id", 121).put("method", "call")
                        .put("params", JSONArray().put(token).put("zwrt_wlan").put("wlan_uci_get_section")
                            .put(JSONObject().put("section", "radio5"))))
                val radioReply = ubusPost(ip, "router_get_status", radioPayload, timeoutMs.coerceAtLeast(8000))
                for (index in 0 until radioReply.length()) {
                    val response = radioReply.optJSONObject(index) ?: continue
                    val radio = when (response.optInt("id")) { 120 -> "radio2"; 121 -> "radio5"; else -> continue }
                    val obj = ubusObject(response) ?: continue
                    listOf("channel", "maxassoc").forEach { field ->
                        if (obj.has(field)) merged.put("wifi_" + radio + "_" + field, obj.opt(field))
                    }
                    responseMap.put("zwrt_wlan.wlan_uci_get_section:" + radio, obj)
                }
            } catch (_: Exception) { /* Optional radio metadata must not interrupt core telemetry. */ }

            // Key log WebUI endpoint uses the rotating webtoken cookie from /ubus/ responses.
            val webtoken = routerWebToken
            if (token != null && !webtoken.isNullOrBlank()) {
                try {
                    val connection = (URL("http://$ip/log/keylog/keylog.type?_=" + System.currentTimeMillis()).openConnection() as HttpURLConnection).apply {
                        requestMethod = "GET"
                        connectTimeout = timeoutMs.coerceAtLeast(8000)
                        readTimeout = timeoutMs.coerceAtLeast(8000)
                        setRequestProperty("Referer", "http://$ip/index.html")
                        setRequestProperty("Accept", "text/plain, */*")
                        setRequestProperty("Cookie", "webtoken=\"$webtoken\"")
                        setRequestProperty("X-Requested-With", "XMLHttpRequest")
                    }
                    val responseCode = connection.responseCode
                    val logText = try {
                        val stream = if (responseCode in 200..299) connection.inputStream else connection.errorStream
                        stream?.bufferedReader()?.use { it.readText().take(2 * 1024 * 1024) }.orEmpty()
                    } finally { connection.disconnect() }
                    if (responseCode !in 200..299) throw java.io.IOException("HTTP $responseCode: " + logText.take(180))
                    merged.put("_router_log_insights", parseRouterKeylog(logText))
                } catch (e: Exception) {
                    merged.put("_router_log_insights", JSONObject().put("available", false)
                        .put("error", e.javaClass.simpleName + ": " + (e.localizedMessage ?: "gagal membaca key log")))
                    logError("router", "keylog_fetch", e, mapOf("router_ip" to ip))
                }
            }
            if (responseMap.length() == 0) return null
            merged.put("_ubus_responses", responseMap)
            merged.put("_authenticated", token != null && routerSessionToken != null)
            return merged
        }

        private fun parseRouterKeylog(raw: String): JSONObject {
            val explicitTerms = listOf("system reboot", "rebooting system", "kernel boot",
                "boot completed", "starting kernel", "system startup complete")
            val serviceTerms = listOf("notifydaemonready", "load_wireless_config_to_current",
                "handle_wlan_config_init", "reload_wireless_and_diff_config")
            val lineRegex = Regex("^(\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2})\\s*:\\s*(.*)$")
            val explicit = JSONArray()
            val service = JSONArray()
            val lines = raw.lineSequence().toList().takeLast(20000)
            for (line in lines) {
                val match = lineRegex.find(line.trim()) ?: continue
                val stamp = match.groupValues[1]
                if (stamp.startsWith("2000-01-01") || stamp.startsWith("1970-01-01")) continue
                val message = match.groupValues[2]
                val lower = message.lowercase(Locale.ROOT)
                val target = when {
                    explicitTerms.any { lower.contains(it) } -> explicit
                    serviceTerms.any { lower.contains(it) } -> service
                    else -> null
                } ?: continue
                if (target.length() >= 20) continue
                target.put(JSONObject().put("timestamp", stamp)
                    .put("type", if (target === explicit) "explicit_boot_marker" else "service_initialization")
                    .put("confidence", if (target === explicit) "high" else "low")
                    .put("description", message.take(180)))
            }
            val combined = ArrayList<JSONObject>()
            for (index in 0 until explicit.length()) explicit.optJSONObject(index)?.let { combined.add(it) }
            for (index in 0 until service.length()) service.optJSONObject(index)?.let { combined.add(it) }
            combined.sortBy { it.optString("timestamp") }
            val events = JSONArray()
            combined.takeLast(40).forEach { events.put(it) }
            val last = if (events.length() > 0) events.optJSONObject(events.length() - 1) else null
            return JSONObject().put("available", true).put("line_count", lines.size)
                .put("explicit_boot_detected", explicit.length() > 0)
                .put("system_uptime_available", false).put("events", events)
                .put("last_event", last ?: JSONObject.NULL)
                .put("note", if (explicit.length() > 0) "Penanda boot eksplisit ditemukan di key log."
                    else "Tidak ada penanda boot eksplisit. Inisialisasi Wi-Fi/layanan tidak dihitung sebagai reboot.")
        }

        private fun buildRouterData(): String {
            val data = JSONObject()
            val targetIp = routerIp()
            try {
                val telemetry = requestRouter(targetIp, 5000)
                if (telemetry != null && telemetry.length() > 0) {
                    val keys = telemetry.keys()
                    while (keys.hasNext()) { val key = keys.next(); data.put(key, telemetry.opt(key)) }
                    data.put("_router_fetch_ok", true)
                } else {
                    val detail = "Router tidak mengembalikan data telemetry yang dikenali. Periksa koneksi lokal, alamat router, dan endpoint ubus."
                    errorLog.add("router", "unrecognized_response", detail,
                        mapOf("router_ip" to targetIp), dedupeKey = "router:unrecognized:$targetIp")
                    data.put("_router_fetch_ok", false)
                    data.put("_router_error", detail)
                }
            } catch (e: Exception) {
                logError("router", "get_router_data", e, mapOf("router_ip" to targetIp, "timeout_ms" to 5000))
                data.put("_router_fetch_ok", false)
                data.put("_router_error", "Request router gagal: ${e.javaClass.simpleName}. Periksa koneksi lokal dan izin akses jaringan.")
            }
            data.put("internet_ok", internetState())
            return data.toString()
        }

        // Versi sinkron dipertahankan untuk kompatibilitas; halaman memakai requestRouterData().
        @JavascriptInterface
        fun getRouterData(): String = buildRouterData()

        // Mengambil data di thread latar lalu mengirim hasilnya ke window.onRouterData (tanpa memblokir UI).
        @JavascriptInterface
        fun requestRouterData() {
            if (!routerFetchBusy.compareAndSet(false, true)) {
                val busyResult = JSONObject()
                    .put("_router_fetch_ok", false)
                    .put("_router_error", "Pengambilan data router sebelumnya masih berjalan. Coba lagi sebentar.")
                    .put("internet_ok", internetState())
                runOnUiThread {
                    webView.evaluateJavascript("window.onRouterData && window.onRouterData($busyResult);", null)
                }
                return
            }
            Thread {
                val json = try { buildRouterData() } catch (e: Exception) {
                    logError("router", "request_router_data", e)
                    JSONObject().put("_router_fetch_ok", false)
                        .put("_router_error", "Pengambilan data router gagal: ${e.javaClass.simpleName}.")
                        .put("internet_ok", internetState()).toString()
                }
                routerFetchBusy.set(false)
                val script = "window.onRouterData && window.onRouterData($json);"
                runOnUiThread { webView.evaluateJavascript(script, null) }
            }.start()
        }

        private fun checkInternet(): Boolean = try {
            val connection = URL("http://1.1.1.1").openConnection() as HttpURLConnection
            connection.connectTimeout = 1500; connection.readTimeout = 1500
            connection.connect(); connection.disconnect(); true
        } catch (e: Exception) {
            // Internet putus adalah kondisi yang perlu terlihat saat diagnosa (digabung per jenis error).
            logError("internet", "check_internet", e, mapOf("url" to "http://1.1.1.1", "timeout_ms" to 1500), level = "warning")
            false
        }
    }
}
