package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/** Small persistent, redacted native diagnostic ring buffer for background workers. */
internal object PersistentAndroidDiagnostics {
    private const val FILE_NAME = "android_diagnostics.json"
    private const val MAX_ENTRIES = 200
    private val lock = Any()
    private val secretKey = Regex("authorization|cookie|token|password|secret|api[-_]?key|sim_iccid|sim_imsi|msisdn", RegexOption.IGNORE_CASE)
    private val secretValue = Regex("(password|token|cookie|authorization|secret|api[-_]?key)(\\s*[=:]\\s*)[\"']?[^,\\s\"'&}]+", RegexOption.IGNORE_CASE)
    private val bearerValue = Regex("Bearer\\s+[A-Za-z0-9._~+/-]+=*", RegexOption.IGNORE_CASE)

    private fun sanitize(value: String): String =
        bearerValue.replace(secretValue.replace(value.take(600), "$1$2[REDACTED]"), "Bearer [REDACTED]")

    fun append(
        context: Context,
        source: String,
        operation: String,
        message: String,
        level: String = "info",
        details: Map<String, Any?> = emptyMap()
    ) = synchronized(lock) {
        try {
            val file = File(context.filesDir, FILE_NAME)
            val entries = if (file.isFile) JSONArray(file.readText(Charsets.UTF_8)) else JSONArray()
            val now = formatTime(Date())
            val safeDetails = JSONObject()
            details.forEach { (key, value) ->
                safeDetails.put(key, if (secretKey.containsMatchIn(key)) "[disembunyikan]" else safeValue(value))
            }
            entries.put(JSONObject()
                .put("id", System.currentTimeMillis())
                .put("time", now)
                .put("last_seen", now)
                .put("count", 1)
                .put("level", level)
                .put("source", source.take(80))
                .put("operation", operation.take(100))
                 .put("message", sanitize(message))
                .put("details", safeDetails))
            val trimmed = JSONArray()
            for (i in (entries.length() - MAX_ENTRIES).coerceAtLeast(0) until entries.length()) {
                trimmed.put(entries.get(i))
            }
            val temp = File(context.filesDir, "$FILE_NAME.tmp")
            val backup = File(context.filesDir, "$FILE_NAME.bak")
            FileOutputStream(temp).use { stream ->
                stream.write(trimmed.toString().toByteArray(Charsets.UTF_8))
                stream.fd.sync()
            }
            if (file.exists()) {
                if (backup.exists() && !backup.delete()) { temp.delete(); return@synchronized }
                if (!file.renameTo(backup)) { temp.delete(); return@synchronized }
            }
            if (!temp.renameTo(file)) {
                temp.delete()
                if (backup.exists() && !file.exists()) backup.renameTo(file)
                return@synchronized
            }
            if (backup.exists()) backup.delete()
        } catch (_: Exception) {
            // Diagnostics must never break the application or background backup.
        }
    }

    fun read(context: Context): JSONArray = synchronized(lock) {
        try {
            val file = File(context.filesDir, FILE_NAME)
            val backup = File(context.filesDir, "$FILE_NAME.bak")
            try {
                if (file.isFile) JSONArray(file.readText(Charsets.UTF_8))
                else if (backup.isFile) JSONArray(backup.readText(Charsets.UTF_8))
                else JSONArray()
            } catch (_: Exception) {
                if (backup.isFile) JSONArray(backup.readText(Charsets.UTF_8)) else JSONArray()
            }
        } catch (_: Exception) {
            JSONArray()
        }
    }

    private fun safeValue(value: Any?): Any = when (value) {
        null -> JSONObject.NULL
        is String -> sanitize(value)
        is Number, is Boolean -> value
        else -> value.toString().take(600)
    }

    private fun formatTime(date: Date): String {
        val zone = TimeZone.getDefault()
        val offset = zone.getOffset(date.time)
        val label = when (offset) {
            7 * 60 * 60 * 1000 -> "WIB"
            8 * 60 * 60 * 1000 -> "WITA"
            9 * 60 * 60 * 1000 -> "WIT"
            else -> zone.getDisplayName(zone.inDaylightTime(date), TimeZone.SHORT, Locale.US)
        }
        return SimpleDateFormat("dd MMM yyyy HH:mm:ss", Locale("id", "ID")).format(date) + " " + label
    }
}
