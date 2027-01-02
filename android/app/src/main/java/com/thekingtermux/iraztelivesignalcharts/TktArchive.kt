package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/**
 * Safe ZIP-container primitives for the cross-platform .tkt format.
 *
 * This deliberately handles the unencrypted archive layer only. Encrypted envelopes
 * and Ed25519 signing must be verified by their dedicated implementations before
 * an archive is treated as authenticated or trusted.
 */
internal object TktArchive {
    const val FORMAT_ID = "ira-zte-live-signal-charts-backup"
    const val SCHEMA_VERSION = 1
    const val MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
    const val MAX_FILE_BYTES = 16 * 1024 * 1024
    const val MAX_ENTRIES = 17

    private val knownFiles = mapOf(
        "config.json" to "configuration",
        "preferences.json" to "preferences",
        "history.json" to "monitoring",
        "device.json" to "devices",
        "keylog.json" to "events",
        "data_usage.json" to "data_usage",
        "wan_diagnostics.json" to "wan_diagnostics"
    )

    data class Inspection(
        val metadata: JSONObject,
        val manifest: JSONObject,
        val files: Map<String, ByteArray>,
        val signature: JSONObject?,
        val signatureStatus: TktSignature.Result
    )

    fun build(
        metadata: JSONObject,
        appVersion: String,
        sourcePlatform: String,
        exportedAt: String,
        payloads: Map<String, ByteArray>,
        author: String = "Android user",
        description: String = "Configuration and monitoring data backup",
        signingIdentity: TktSignature.SigningIdentity? = null
    ): ByteArray {
        require(payloads.isNotEmpty()) { "Tidak ada data aplikasi yang tersedia untuk dibackup." }
        require(payloads.size <= knownFiles.size) { "Jumlah file backup melebihi batas." }
        // Sanitize secrets before creating the manifest so no portable archive can leak
        // router credentials, session material, cookies, or private keys.
        val safePayloads = payloads.mapValues { (name, bytes) -> sanitizePayload(name, bytes) }
        val entries = JSONObject()
        safePayloads.toSortedMap().forEach { (name, bytes) ->
            require(name in knownFiles) { "File backup tidak dikenal: $name" }
            val limit = if (name == "wan_diagnostics.json") 5 * 1024 * 1024 else MAX_FILE_BYTES
            require(bytes.size <= limit) { "$name melebihi batas ukuran." }
            entries.put(name, JSONObject()
                .put("size", bytes.size)
                .put("sha256", sha256(bytes))
                .put("category", knownFiles.getValue(name)))
        }
        val manifest = JSONObject()
            .put("format", FORMAT_ID)
            .put("schema_version", SCHEMA_VERSION)
            .put("app_version", appVersion)
            .put("source_platform", sourcePlatform)
            .put("exported_at", exportedAt)
            .put("files", entries)
            .put("missing_optional_files", org.json.JSONArray())
            .put("portable_files", org.json.JSONArray(listOf(
                "preferences.json", "history.json", "device.json", "keylog.json",
                "data_usage.json", "wan_diagnostics.json"
            )))
            .put("device_specific_fields", JSONObject().put("config.json",
                org.json.JSONArray(listOf("router_ip", "router_ip_confirmed"))))
            .put("excluded_device_bound_secrets", org.json.JSONArray(listOf(
                "router_password_protected (DPAPI)", "router_remember_password",
                "router_auto_login", "session_token", "cookie"
            )))
            .put("encryption", JSONObject().put("enabled", false))

        val archiveMetadata = JSONObject(metadata.toString())
            .put("schema", "org.thekingtermux.artifact-metadata")
            .put("schema_version", 1)
            .put("app_name", "IRA ZTE Live Signal Charts")
            .put("product", "IRA ZTE Live Signal Charts")
            .put("author", author.take(120))
            .put("description", description.take(1000))
            .put("owner", author.take(120))
            .put("title", "IRA ZTE Live Signal Charts Backup")
            .put("subject", description.take(1000))
            .put("created", exportedAt)
            .put("modified", exportedAt)
            .put("created_at", exportedAt)
            .put("modified_at", exportedAt)
            .put("keywords", org.json.JSONArray().put("Backup").put("IRA ZTE Live Signal Charts").put("TKT"))
            .put("copyright", if (signingIdentity != null) "Copyright (c) Android Personal" else "Backup created by application user")
            .put("property_schema", "org.thekingtermux.artifact-metadata/v1")
        if (archiveMetadata.optString("archive_id").isBlank()) {
            archiveMetadata.put("archive_id", "TKT-" + java.util.UUID.randomUUID().toString()
                .replace("-", "").uppercase(Locale.ROOT).take(24))
        }
        if (!archiveMetadata.has("signature")) archiveMetadata.put("signature",
            JSONObject().put("status", "unsigned").put("algorithm", JSONObject.NULL)
                .put("signer", JSONObject.NULL).put("verified_at", JSONObject.NULL))
        if (!archiveMetadata.has("trust")) archiveMetadata.put("trust",
            JSONObject().put("status", "not_applicable").put("authority", JSONObject.NULL).put("reason", JSONObject.NULL))
        val signature = signingIdentity?.let { identity ->
            archiveMetadata.put("signer", JSONObject()
                .put("display_name", identity.displayName)
                .put("identity_type", "personal")
                .put("fingerprint", identity.fingerprint)
                .put("algorithm", "Ed25519"))
            archiveMetadata.put("signature", JSONObject()
                .put("status", "present")
                .put("algorithm", "Ed25519")
                .put("signer", JSONObject.NULL)
                .put("verified_at", JSONObject.NULL))
            archiveMetadata.put("trust", JSONObject()
                .put("status", "unknown")
                .put("authority", JSONObject.NULL)
                .put("reason", "Signer trust is evaluated separately from signature validity."))
            TktSignature.create(archiveMetadata, manifest, identity)
        }
        val output = ByteArrayOutputStream()
        ZipOutputStream(output).use { zip ->
            // Keep metadata first and stored, matching the Windows archive convention.
            putEntry(zip, "metadata.json", archiveMetadata.toString(2).toByteArray(Charsets.UTF_8), true)
            putEntry(zip, "manifest.json", manifest.toString(2).toByteArray(Charsets.UTF_8))
            signature?.let { putEntry(zip, "signature.json", it.toString(2).toByteArray(Charsets.UTF_8)) }
            safePayloads.toSortedMap().forEach { (name, bytes) -> putEntry(zip, name, bytes) }
        }
        val result = output.toByteArray()
        require(result.size <= MAX_ARCHIVE_BYTES) { "Ukuran backup melebihi batas 64 MB." }
        return result
    }

    fun inspect(raw: ByteArray, trustedFingerprints: Set<String> = emptySet(), diagnosticsContext: Context? = null): Inspection {
        require(raw.isNotEmpty() && raw.size <= MAX_ARCHIVE_BYTES) {
            "Ukuran arsip backup tidak valid."
        }
        // The encrypted envelope has its own magic prefix and must not be interpreted as ZIP.
        require(!raw.copyOfRange(0, minOf(raw.size, 13)).toString(Charsets.US_ASCII)
            .startsWith("IRA-TKT-ENC1")) {
            "Backup terenkripsi harus didekripsi dan diautentikasi sebelum diperiksa."
        }
        val contents = linkedMapOf<String, ByteArray>()
        var total = 0L
        ZipInputStream(ByteArrayInputStream(raw)).use { zip ->
            while (true) {
                val entry = zip.nextEntry ?: break
                require(!entry.isDirectory && isSafeName(entry.name)) {
                    "Arsip berisi path atau entry yang tidak diizinkan."
                }
                require(entry.name !in contents) { "Arsip memiliki nama file duplikat." }
                require(entry.name in setOf("metadata.json", "manifest.json", "signature.json") ||
                    entry.name in knownFiles) { "Arsip berisi file yang tidak dikenal." }
                val limit = when (entry.name) {
                    "wan_diagnostics.json" -> 5 * 1024 * 1024
                    in knownFiles -> MAX_FILE_BYTES
                    else -> 1024 * 1024
                }
                val bytes = readBounded(zip, limit)
                total += bytes.size
                require(total <= MAX_ARCHIVE_BYTES) { "Isi arsip melebihi batas ukuran." }
                contents[entry.name] = bytes
                zip.closeEntry()
                require(contents.size <= MAX_ENTRIES) { "Jumlah entry arsip melebihi batas." }
            }
        }
        require(contents.keys.firstOrNull() == "metadata.json") {
            "metadata.json harus menjadi entry pertama pada arsip .tkt."
        }
        val metadata = JSONObject(contents["metadata.json"]!!.toString(Charsets.UTF_8))
        val manifest = JSONObject(contents["manifest.json"]?.toString(Charsets.UTF_8)
            ?: throw IllegalArgumentException("manifest.json tidak ditemukan."))
        require(manifest.optString("format") == FORMAT_ID &&
            manifest.optInt("schema_version", -1) == SCHEMA_VERSION) {
            "Format atau versi schema backup tidak didukung."
        }
        require(metadata.optString("app_name") == "IRA ZTE Live Signal Charts") {
            "Metadata aplikasi tidak valid."
        }
        if (metadata.has("schema")) {
            require(metadata.optString("schema") == "org.thekingtermux.artifact-metadata" &&
                metadata.optInt("schema_version", -1) == 1) { "Artifact metadata schema tidak didukung." }
            for (field in listOf("author", "owner", "title", "subject", "created", "modified", "copyright", "archive_id")) {
                require(metadata.optString(field).isNotBlank()) { "Metadata $field wajib diisi." }
            }
            require(metadata.optJSONArray("keywords") != null) { "Metadata keywords tidak valid." }
            val signatureMetadata = metadata.optJSONObject("signature")
                ?: throw IllegalArgumentException("Metadata signature tidak valid.")
            val trustMetadata = metadata.optJSONObject("trust")
                ?: throw IllegalArgumentException("Metadata trust tidak valid.")
            require(signatureMetadata.optString("status") in setOf("unsigned", "present", "present-unverified", "valid", "invalid", "unsupported")) {
                "Status signature metadata tidak valid."
            }
            require(trustMetadata.optString("status") in setOf("trusted", "untrusted", "unknown", "not_applicable")) {
                "Status trust metadata tidak valid."
            }
            if (signatureMetadata.optString("status") != "valid") {
                require(trustMetadata.optString("status") != "trusted") { "Signature non-valid tidak boleh dipercaya." }
            }
        }
        for ((field, limit) in listOf("author" to 120, "description" to 1000, "archive_id" to 80)) {
            require(metadata.optString(field).length <= limit) { "Metadata $field tidak valid." }
        }
        val declared = manifest.optJSONObject("files")
            ?: throw IllegalArgumentException("Daftar file manifest tidak valid.")
        val payloads = contents.filterKeys { it in knownFiles }
        require(payloads.isNotEmpty() && payloads.size == declared.length()) {
            "Isi file tidak cocok dengan manifest."
        }
        payloads.forEach { (name, bytes) ->
            val spec = declared.optJSONObject(name)
                ?: throw IllegalArgumentException("Manifest tidak mendeklarasikan $name.")
            val limit = if (name == "wan_diagnostics.json") 5 * 1024 * 1024 else MAX_FILE_BYTES
            require(bytes.size <= limit && spec.optInt("size", -1) == bytes.size &&
                spec.optString("sha256").equals(sha256(bytes), ignoreCase = true) &&
                spec.optString("category") == knownFiles[name]) {
                "Validasi ukuran/checksum gagal untuk $name."
            }
            validatePayload(name, bytes)
        }
        val signature = contents["signature.json"]?.let { JSONObject(it.toString(Charsets.UTF_8)) }
        val declaredSignatureStatus = metadata.optJSONObject("signature")?.optString("status", "unsigned") ?: "unsigned"
        if (signature == null) require(declaredSignatureStatus == "unsigned") {
            "Metadata menyatakan signature tersedia, tetapi signature.json tidak ditemukan."
        } else if (metadata.has("schema")) {
            require(declaredSignatureStatus in setOf("present", "present-unverified", "valid")) {
                "Status metadata tidak mengizinkan signature yang disertakan."
            }
        }
        val signatureStatus = TktSignature.verify(metadata, manifest, signature, trustedFingerprints)
        if (diagnosticsContext != null && signature != null) {
            PersistentAndroidDiagnostics.append(
                diagnosticsContext, "backup", "tkt_signature_verification",
                if (signatureStatus.valid) "TKT signature verification completed."
                else "TKT signature verification failed: ${signatureStatus.reason ?: "unknown reason"}",
                if (signatureStatus.valid) "info" else "error",
                signatureStatus.diagnostics + mapOf(
                    "archive_size_bytes" to raw.size,
                    "archive_id" to metadata.optString("archive_id", ""),
                    "source_platform" to manifest.optString("source_platform", "unknown"),
                    "app_version" to manifest.optString("app_version", "unknown"),
                    "signature_status" to signatureStatus.status,
                    "signature_valid" to signatureStatus.valid
                )
            )
        }
        require(signatureStatus.valid || signatureStatus.status == "unsigned") {
            "Signature backup tidak valid: ${signatureStatus.reason ?: "verifikasi gagal"}"
        }
        return Inspection(metadata, manifest, payloads, signature, signatureStatus)
    }


    private val portablePreferenceKeys = setOf(
        "auto_update_check", "router_freq", "router_ping_freq", "router_theme",
        "suppress_internet_popup", "suppress_tower_popup", "update_channel",
        "update_hidden_series", "update_skipped_tag", "signal_history_paused",
        "quality_history_paused", "history_pointer_details_hidden", "usage_history_paused",
        "signal_history_paused_phase", "quality_history_paused_phase", "usage_history_paused_phase"
    )
    private val sensitiveKeyParts = listOf(
        "password", "passwd", "cookie", "token", "secret", "credential",
        "authorization", "apikey", "privatekey", "session"
    )
    private val sensitiveKeys = setOf(
        "routerpasswordprotected", "routerpassword", "routerloginpassword",
        "routerrememberpassword", "routerautologin", "password", "passwordprotected",
        "cookie", "sessiontoken", "routersessiontoken", "sessiontoken", "webtoken"
    )

    /** Export-side recursive redaction matching backup_manager.py _redact_sensitive. */
    private fun sanitizePayload(name: String, raw: ByteArray): ByteArray {
        val parsed = JSONObject(raw.toString(Charsets.UTF_8))
        val clean = sanitizeObject(parsed)
        validateObject(name, clean, rejectSensitive = false)
        return clean.toString(2).toByteArray(Charsets.UTF_8)
    }

    private fun sanitizeObject(source: JSONObject): JSONObject {
        val result = JSONObject()
        val keys = source.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            val normalized = key.lowercase(Locale.ROOT).filter(Char::isLetterOrDigit)
            if (normalized in sensitiveKeys || sensitiveKeyParts.any { normalized.contains(it) }) continue
            val value = source.get(key)
            result.put(key, when (value) {
                is JSONObject -> sanitizeObject(value)
                is org.json.JSONArray -> sanitizeArray(value)
                else -> value
            })
        }
        return result
    }

    private fun sanitizeArray(source: org.json.JSONArray): org.json.JSONArray {
        val result = org.json.JSONArray()
        for (index in 0 until source.length()) {
            val value = source.get(index)
            result.put(when (value) {
                is JSONObject -> sanitizeObject(value)
                is org.json.JSONArray -> sanitizeArray(value)
                else -> value
            })
        }
        return result
    }

    private fun validatePayload(name: String, raw: ByteArray) {
        val parsed = JSONObject(raw.toString(Charsets.UTF_8))
        val sanitized = sanitizeObject(parsed)
        require(canonicalJson(parsed) == canonicalJson(sanitized)) {
            "$name berisi kredensial atau material sesi yang tidak boleh dipulihkan."
        }
        validateObject(name, parsed, rejectSensitive = true)
    }

    private fun validateObject(name: String, value: JSONObject, rejectSensitive: Boolean) {
        require(name in knownFiles) { "File backup tidak dikenal: $name" }
        if (rejectSensitive) {
            val sanitized = sanitizeObject(value)
            require(canonicalJson(value) == canonicalJson(sanitized)) {
                "$name berisi kredensial atau material sesi yang tidak boleh dipulihkan."
            }
        }
        if (name == "preferences.json") {
            val keys = mutableListOf<String>()
            val iterator = value.keys()
            while (iterator.hasNext()) keys.add(iterator.next())
            require(keys.all { it in portablePreferenceKeys }) {
                "preferences.json berisi preferensi yang tidak diizinkan."
            }
        }
        if (name == "wan_diagnostics.json") {
            val events = value.optJSONArray("events")
            require(value.optInt("schema_version", -1) == 1 && events != null) {
                "Skema wan_diagnostics.json tidak valid."
            }
            require(events.length() <= 2000 && (0 until events.length()).all { events.opt(it) is JSONObject }) {
                "Riwayat WAN harus berisi maksimal 2.000 event berbentuk objek."
            }
        }
    }

    private fun canonicalJson(value: Any?): String = when (value) {
        null, JSONObject.NULL -> "null"
        is JSONObject -> {
            val keys = mutableListOf<String>()
            val iterator = value.keys()
            while (iterator.hasNext()) keys.add(iterator.next())
            keys.sorted().joinToString(",", "{", "}") { key ->
                JSONObject.quote(key) + ":" + canonicalJson(value.get(key))
            }
        }
        is org.json.JSONArray -> (0 until value.length()).joinToString(",", "[", "]") { canonicalJson(value.get(it)) }
        is String -> JSONObject.quote(value)
        is Boolean, is Number -> value.toString()
        else -> JSONObject.quote(value.toString())
    }

    private fun putEntry(zip: ZipOutputStream, name: String, bytes: ByteArray, stored: Boolean = false) {
        val entry = ZipEntry(name)
        if (stored) {
            val crc = java.util.zip.CRC32().apply { update(bytes) }
            entry.method = ZipEntry.STORED
            entry.size = bytes.size.toLong()
            entry.compressedSize = bytes.size.toLong()
            entry.crc = crc.value
        }
        zip.putNextEntry(entry)
        zip.write(bytes)
        zip.closeEntry()
    }

    private fun readBounded(input: java.io.InputStream, limit: Int): ByteArray {
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(8192)
        while (true) {
            val count = input.read(buffer)
            if (count < 0) break
            require(output.size() + count <= limit) { "Entry arsip melebihi batas ukuran." }
            output.write(buffer, 0, count)
        }
        return output.toByteArray()
    }

    private fun isSafeName(name: String): Boolean =
        name.isNotBlank() && !name.startsWith("/") && !name.startsWith("\\") &&
            !name.contains('\\') && name.split('/').none { it == ".." || it.isBlank() }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
}
