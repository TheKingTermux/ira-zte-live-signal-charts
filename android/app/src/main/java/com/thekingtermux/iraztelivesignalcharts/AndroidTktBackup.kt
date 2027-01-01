package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Cross-platform TKT backup collection and transactional restore for Android. */
internal object AndroidTktBackup {
    private val dataFiles = listOf(
        "history.json", "device.json", "keylog.json", "data_usage.json", "wan_diagnostics.json"
    )
    private val categoryByFile = mapOf(
        "config.json" to "configuration", "preferences.json" to "preferences",
        "history.json" to "monitoring", "device.json" to "devices",
        "keylog.json" to "events", "data_usage.json" to "data_usage",
        "wan_diagnostics.json" to "wan_diagnostics"
    )
    private val allCategories = categoryByFile.values.toSet()

    fun create(context: Context, password: String? = null, categories: Set<String> = allCategories): ByteArray {
        val payloads = linkedMapOf<String, ByteArray>()
        dataFiles.filter { categoryByFile[it]?.let { category -> category in categories } == true }.forEach { name ->
            val file = File(context.filesDir, name)
            if (file.isFile) {
                require(file.length() <= TktArchive.MAX_FILE_BYTES) { "$name melebihi batas ukuran backup." }
                val bytes = file.readBytes()
                JSONObject(bytes.toString(Charsets.UTF_8))
                payloads[name] = bytes
            }
        }
        val settings = context.getSharedPreferences("ira_settings", Context.MODE_PRIVATE)
        val config = JSONObject()
        settings.getString("router_ip", null)?.let { config.put("router_ip", it) }
        if (settings.contains("router_ip_confirmed")) {
            config.put("router_ip_confirmed", settings.getBoolean("router_ip_confirmed", false))
        }
        if (config.length() > 0 && "configuration" in categories) payloads["config.json"] = config.toString(2).toByteArray(Charsets.UTF_8)

        val preferences = JSONObject()
        settings.all.entries.filter { it.key.startsWith("chart_pref_") && it.value is String }
            .sortedBy { it.key }
            .forEach { preferences.put(it.key.removePrefix("chart_pref_"), it.value as String) }
        if (preferences.length() > 0 && "preferences" in categories) payloads["preferences.json"] = preferences.toString(2).toByteArray(Charsets.UTF_8)
        require(payloads.isNotEmpty()) { "Tidak ada data aplikasi yang tersedia untuk dibackup." }

        val exportedAt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).format(Date())
        val version = runCatching {
            context.packageManager.getPackageInfo(context.packageName, 0).versionName
        }.getOrNull() ?: "unknown"
        val zip = TktArchive.build(
            JSONObject(), version, "android", exportedAt, payloads,
            "Android user", "Configuration and monitoring data backup",
            signingIdentity = TktIdentity.loadOrCreate(context)
        )
        val encrypted = password?.takeIf { it.isNotEmpty() }?.let {
            TktEncryption.encrypt(zip, it.toCharArray())
        } ?: zip
        // The writer's output must pass the same reader before it is offered to the user.
        if (encrypted.firstBytesAreEncrypted()) {
            TktArchive.inspect(TktEncryption.decrypt(encrypted, requireNotNull(password).toCharArray()), TktIdentity.loadTrustedFingerprints(context))
        } else {
            TktArchive.inspect(encrypted, TktIdentity.loadTrustedFingerprints(context))
        }
        return encrypted
    }

    fun automaticBackupStatus(context: Context): JSONObject {
        val directory = File(context.filesDir, "auto-backups")
        val backups = directory.listFiles { file ->
            file.isFile && file.name.startsWith("IRA-ZTE-Auto-") && file.extension == "tkt"
        }?.sortedByDescending { it.lastModified() }.orEmpty()
        val state = context.getSharedPreferences("ira_tkt_backup_state", Context.MODE_PRIVATE)
        return JSONObject()
            .put("success", true)
            .put("count", backups.size)
            .put("max_backups", 7)
            .put("latest_file", backups.firstOrNull()?.name ?: JSONObject.NULL)
            .put("latest_modified", backups.firstOrNull()?.lastModified() ?: JSONObject.NULL)
            .put("total_bytes", backups.sumOf { it.length() })
            .put("last_success_epoch", state.getLong("last_success_epoch", 0L))
            .put("directory_available", directory.isDirectory)
    }

    fun deleteAutomaticBackups(context: Context): JSONObject {
        val directory = File(context.filesDir, "auto-backups")
        val backups = directory.listFiles { file ->
            file.isFile && file.name.startsWith("IRA-ZTE-Auto-") && file.extension == "tkt"
        }.orEmpty()
        var deleted = 0
        val failures = org.json.JSONArray()
        backups.forEach { file ->
            if (file.delete()) deleted++ else failures.put(file.name)
        }
        PersistentAndroidDiagnostics.append(context, "backup", "auto_backup_retention_manual",
            "Automatic backups were manually deleted.", "warning",
            mapOf("deleted_count" to deleted, "failure_count" to failures.length()))
        return JSONObject().put("success", failures.length() == 0)
            .put("deleted_count", deleted).put("failures", failures)
    }

    fun preview(context: Context, raw: ByteArray, password: String?, categories: Set<String>): JSONObject {
        require(raw.isNotEmpty() && raw.size <= TktArchive.MAX_ARCHIVE_BYTES) { "Ukuran backup tidak valid." }
        require(categories.isNotEmpty() && categories.all { it in allCategories }) { "Pilih minimal satu kategori." }
        val encrypted = raw.firstBytesAreEncrypted()
        val plain = if (encrypted) {
            require(!password.isNullOrEmpty()) { "Backup terenkripsi. Masukkan password backup." }
            TktEncryption.decrypt(raw, password.toCharArray())
        } else raw
        val inspection = TktArchive.inspect(plain, TktIdentity.loadTrustedFingerprints(context))
        val files = JSONArray()
        inspection.files.forEach { (name, bytes) ->
            val category = categoryByFile[name] ?: return@forEach
            if (category in categories) {
                files.put(JSONObject().put("name", name).put("category", category).put("size_bytes", bytes.size))
            }
        }
        return JSONObject()
            .put("valid", true)
            .put("encrypted", encrypted)
            .put("size_bytes", raw.size)
            .put("app_version", inspection.manifest.optString("app_version", "unknown"))
            .put("source_platform", inspection.manifest.optString("source_platform", "unknown"))
            .put("exported_at", inspection.manifest.optString("exported_at", "unknown"))
            .put("schema_version", inspection.manifest.optInt("schema_version", 0))
            .put("author", inspection.metadata.optString("author", "unknown"))
            .put("description", inspection.metadata.optString("description", ""))
            .put("archive_id", inspection.metadata.optString("archive_id", ""))
            .put("signature_status", inspection.signatureStatus.status)
            .put("signature_trusted", inspection.signatureStatus.trusted)
            .put("signer_fingerprint", inspection.signatureStatus.fingerprint ?: JSONObject.NULL)
            .put("files", files)
            .put("missing_optional_files", inspection.manifest.optJSONArray("missing_optional_files") ?: JSONArray())
    }

    fun restoreLatestAutoBackup(context: Context, mode: String, categories: Set<String> = allCategories): JSONObject {
        val directory = File(context.filesDir, "auto-backups")
        val latest = directory.listFiles { file ->
            file.isFile && file.name.startsWith("IRA-ZTE-Auto-") && file.extension == "tkt"
        }?.maxWithOrNull(compareBy<File> { it.lastModified() }.thenBy { it.name })
            ?: throw IllegalStateException("Belum ada backup otomatis yang tersedia.")
        require(latest.length() <= TktArchive.MAX_ARCHIVE_BYTES) { "Backup otomatis melebihi batas ukuran." }
        val bytes = latest.readBytes()
        val result = restore(context, bytes, null, mode, categories)
        result.put("backup_file", latest.name)
        return result
    }

    fun restore(context: Context, raw: ByteArray, password: String?, mode: String, categories: Set<String> = allCategories): JSONObject {
        require(mode == "merge" || mode == "replace") { "Mode restore tidak valid." }
        val plain = if (raw.firstBytesAreEncrypted()) {
            require(!password.isNullOrEmpty()) { "Backup terenkripsi. Masukkan password backup." }
            TktEncryption.decrypt(raw, password.toCharArray())
        } else raw
        val inspection = TktArchive.inspect(plain, TktIdentity.loadTrustedFingerprints(context))
        require(categories.isNotEmpty() && categories.all { it in allCategories }) { "Kategori backup tidak valid atau belum dipilih." }
        val applicable = inspection.files.filterKeys {
            categoryByFile[it]?.let { category -> category in categories } == true && it in dataFiles
        }
        val configIncoming = inspection.files["config.json"]?.takeIf { "configuration" in categories }
        val preferencesIncoming = inspection.files["preferences.json"]?.takeIf { "preferences" in categories }
        require(applicable.isNotEmpty() || configIncoming != null || preferencesIncoming != null) {
            "Backup tidak memiliki data yang dapat dipulihkan."
        }

        val root = context.filesDir
        val settings = context.getSharedPreferences("ira_settings", Context.MODE_PRIVATE)
        val oldSettings = settings.all
        val recoveryDir = File(root, "auto-backups").apply { if (!exists() && !mkdirs()) error("Tidak dapat membuat direktori recovery.") }
        val current = linkedMapOf<String, ByteArray>()
        applicable.keys.forEach { name ->
            val file = File(root, name)
            if (file.isFile) current[name] = file.readBytes()
        }
        if (configIncoming != null) {
            val localConfig = JSONObject()
            settings.getString("router_ip", null)?.let { localConfig.put("router_ip", it) }
            if (settings.contains("router_ip_confirmed")) localConfig.put("router_ip_confirmed", settings.getBoolean("router_ip_confirmed", false))
            if (localConfig.length() > 0) current["config.json"] = localConfig.toString().toByteArray(Charsets.UTF_8)
        }
        if (current.isNotEmpty()) {
            val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
            val recoveryPayloads = current.mapValues { it.value }
            val recoveryZip = TktArchive.build(
                JSONObject(), "android", "android",
                SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).format(Date()),
                recoveryPayloads, "Android recovery", "Pre-restore recovery snapshot",
                signingIdentity = TktIdentity.loadOrCreate(context)
            )
            TktArchive.inspect(recoveryZip)
            FileOutputStream(File(recoveryDir, "IRA-ZTE-Recovery-$stamp.tkt")).use { stream ->
                stream.write(recoveryZip)
                stream.fd.sync()
            }
        }

        val staged = linkedMapOf<String, File>()
        val oldBytes = linkedMapOf<String, ByteArray?>()
        try {
            applicable.forEach { (name, incoming) ->
                val destination = File(root, name)
                val merged = if (mode == "merge" && destination.isFile) {
                    mergeJson(JSONObject(destination.readText(Charsets.UTF_8)), JSONObject(incoming.toString(Charsets.UTF_8)))
                        .toString(2).toByteArray(Charsets.UTF_8)
                } else incoming
                val temp = File(root, "$name.restore.tmp")
                require(merged.size <= TktArchive.MAX_FILE_BYTES) { "$name melebihi batas ukuran." }
                JSONObject(merged.toString(Charsets.UTF_8))
                FileOutputStream(temp).use { stream -> stream.write(merged); stream.fd.sync() }
                staged[name] = temp
                oldBytes[name] = destination.takeIf { it.isFile }?.readBytes()
            }

            staged.forEach { (name, temp) ->
                val destination = File(root, name)
                if (destination.exists()) require(destination.delete()) { "Tidak dapat menyiapkan $name untuk restore." }
                require(temp.renameTo(destination)) { "Tidak dapat menerapkan $name." }
            }

            val editor = settings.edit()
            preferencesIncoming?.let { bytes ->
                val prefs = JSONObject(bytes.toString(Charsets.UTF_8))
                // Replace the selected preference category completely; Merge only fills missing keys.
                if (mode == "replace") {
                    settings.all.keys.filter { it.startsWith("chart_pref_") }.forEach(editor::remove)
                }
                val iterator = prefs.keys()
                while (iterator.hasNext()) {
                    val key = iterator.next()
                    if (key.matches(Regex("[A-Za-z0-9_.-]{1,64}"))) {
                        val prefKey = "chart_pref_$key"
                        if (mode == "replace" || !settings.contains(prefKey)) editor.putString(prefKey, prefs.optString(key))
                    }
                }
            }
            configIncoming?.let { bytes ->
                val config = JSONObject(bytes.toString(Charsets.UTF_8))
                val archivedIp = config.optString("router_ip").trim()
                // Match Windows: router IP and confirmation are device-local and always win.
                if (!settings.contains("router_ip") && archivedIp.isNotEmpty()) {
                    require(isSafeRouterIp(archivedIp)) { "Alamat router pada backup tidak valid." }
                    editor.putString("router_ip", archivedIp)
                    editor.putBoolean("router_ip_confirmed", config.optBoolean("router_ip_confirmed", false))
                }
            }
            require(editor.commit()) { "Tidak dapat menyimpan pengaturan hasil restore." }
        } catch (error: Exception) {
            staged.values.forEach { it.delete() }
            oldBytes.forEach { (name, bytes) ->
                val destination = File(root, name)
                if (bytes == null) destination.delete() else {
                    val rollback = File(root, "$name.rollback.tmp")
                    FileOutputStream(rollback).use { it.write(bytes); it.fd.sync() }
                    if (destination.exists()) destination.delete()
                    rollback.renameTo(destination)
                }
            }
            val editor = settings.edit()
            editor.clear()
            oldSettings.forEach { (key, value) ->
                when (value) {
                    is String -> editor.putString(key, value)
                    is Boolean -> editor.putBoolean(key, value)
                    is Int -> editor.putInt(key, value)
                    is Long -> editor.putLong(key, value)
                    is Float -> editor.putFloat(key, value)
                    is Set<*> -> editor.putStringSet(key, value.filterIsInstance<String>().toSet())
                }
            }
            editor.commit()
            throw error
        }
        return JSONObject()
            .put("success", true)
            .put("mode", mode)
            .put("restored_files", JSONArray(applicable.keys.toList()))
            .put("credentials_preserved", true)
            .put("archive_id", inspection.metadata.optString("archive_id"))
            .put("signature_status", inspection.signatureStatus.status)
            .put("signature_trusted", inspection.signatureStatus.trusted)
            .put("signer_fingerprint", inspection.signatureStatus.fingerprint ?: JSONObject.NULL)
    }

    private fun isSafeRouterIp(value: String): Boolean {
        if (value.length !in 7..253 || value.any { it.isWhitespace() }) return false
        val parts = value.split(".")
        return parts.size == 4 && parts.all { part ->
            part.isNotEmpty() && part.length <= 3 && part.all(Char::isDigit) &&
                part.toIntOrNull()?.let { it in 0..255 } == true
        }
    }

    /** Mirrors backup_manager.py _list_identity / _merge_values exactly: local records win conflicts. */
    private fun mergeJson(local: JSONObject, incoming: JSONObject): JSONObject {
        val result = JSONObject(local.toString())
        val keys = incoming.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            val newValue = incoming.get(key)
            if (!result.has(key)) {
                result.put(key, newValue)
            } else {
                val oldValue = result.get(key)
                when {
                    oldValue is JSONObject && newValue is JSONObject -> result.put(key, mergeJson(oldValue, newValue))
                    oldValue is JSONArray && newValue is JSONArray -> result.put(key, mergeArrays(oldValue, newValue))
                    // Existing local scalar wins conflicts, matching the Windows merge contract.
                }
            }
        }
        return result
    }

    private fun mergeArrays(local: JSONArray, incoming: JSONArray): JSONArray {
        val result = JSONArray()
        val seen = linkedSetOf<String>()
        for (source in listOf(local, incoming)) {
            for (index in 0 until source.length()) {
                val item = source.get(index)
                if (seen.add(listIdentity(item))) result.put(item)
            }
        }
        return result
    }

    private fun listIdentity(item: Any?): String {
        if (item !is JSONObject) return canonicalJson(item)
        for (key in listOf("id", "event_id")) {
            if (item.has(key) && !item.isNull(key) && item.opt(key).toString().isNotEmpty()) {
                return "$key:${item.opt(key)}"
            }
        }
        if (item.has("timestamp") && !item.isNull("timestamp") && item.opt("timestamp").toString().isNotEmpty()) {
            val eventType = when {
                item.optString("type").isNotEmpty() -> item.optString("type")
                item.optString("event").isNotEmpty() -> item.optString("event")
                else -> ""
            }
            return "timestamp:${item.opt("timestamp")}:$eventType"
        }
        for (key in listOf("day", "date")) {
            if (item.has(key) && !item.isNull(key) && item.opt(key).toString().isNotEmpty()) {
                return "$key:${item.opt(key)}"
            }
        }
        if (item.has("mac") && !item.isNull("mac") && item.optString("mac").isNotEmpty()) {
            return "mac:${item.optString("mac").trim().lowercase(Locale.ROOT)}"
        }
        return canonicalJson(item)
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
        is JSONArray -> (0 until value.length()).joinToString(",", "[", "]") { canonicalJson(value.get(it)) }
        is String -> JSONObject.quote(value)
        is Boolean, is Number -> value.toString()
        else -> JSONObject.quote(value.toString())
    }

    private fun ByteArray.firstBytesAreEncrypted(): Boolean {
        val magic = "IRA-TKT-ENC1\n".toByteArray(Charsets.US_ASCII)
        return size >= magic.size && copyOfRange(0, magic.size).contentEquals(magic)
    }
}
