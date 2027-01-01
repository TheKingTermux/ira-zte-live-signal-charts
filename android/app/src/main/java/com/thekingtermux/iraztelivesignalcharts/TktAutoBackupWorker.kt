package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import android.util.Log
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.TimeUnit

/**
 * Daily local .tkt backup. WorkManager persists the schedule across process death and reboot.
 * Android force-stop and OEM battery restrictions can still defer execution until the app is
 * launched again; the startup one-time request is the catch-up path.
 */
internal class TktAutoBackupWorker(
    appContext: Context,
    params: WorkerParameters
) : Worker(appContext, params) {
    override fun doWork(): Result {
        return try {
        val state = applicationContext.getSharedPreferences(STATE_PREFS, Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        val last = state.getLong(KEY_LAST_SUCCESS, 0L)
        if (now - last < DAY_MS) {
            Log.i(TAG, "Automatic backup skipped; next run is not due yet.")
            PersistentAndroidDiagnostics.append(applicationContext, "backup", "auto_backup_skipped_interval", "Automatic backup is not due yet.", "info")
            return Result.success()
        }

        val payloads = linkedMapOf<String, ByteArray>()
        val filesDir = applicationContext.filesDir
        for (name in DATA_FILES) {
            val source = File(filesDir, name)
            if (!source.isFile) continue
            require(source.length() <= TktArchive.MAX_FILE_BYTES) { "$name exceeds backup size limit." }
            val bytes = source.readBytes()
            // Validate JSON before including it; never silently back up malformed state.
            JSONObject(bytes.toString(Charsets.UTF_8))
            payloads[name] = bytes
        }

        val settings = applicationContext.getSharedPreferences("ira_settings", Context.MODE_PRIVATE)
        val portablePreferences = JSONObject()
        settings.all.entries
            .filter { it.key.startsWith("chart_pref_") && it.value is String }
            .sortedBy { it.key }
            .forEach { portablePreferences.put(it.key.removePrefix("chart_pref_"), it.value as String) }
        if (portablePreferences.length() > 0) {
            payloads["preferences.json"] = portablePreferences.toString(2).toByteArray(Charsets.UTF_8)
        }
        require(payloads.isNotEmpty()) { "No application data is available for automatic backup." }

        val exportedAt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).format(Date(now))
        val archive = TktArchive.build(
            metadata = JSONObject(),
            appVersion = runCatching {
                applicationContext.packageManager.getPackageInfo(applicationContext.packageName, 0).versionName
            }.getOrNull() ?: "unknown",
            sourcePlatform = "android",
            exportedAt = exportedAt,
            payloads = payloads,
            author = "Android user",
            description = "Automatic local application backup",
            signingIdentity = TktIdentity.loadOrCreate(applicationContext)
        )
        // Verify the complete archive before it becomes part of the retention set.
        TktArchive.inspect(archive, TktIdentity.loadTrustedFingerprints(applicationContext))

        val backupDir = File(filesDir, "auto-backups").apply { if (!exists() && !mkdirs()) error("Cannot create backup directory.") }
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date(now))
        val target = File(backupDir, "IRA-ZTE-Auto-$stamp.tkt")
        val temporary = File(backupDir, target.name + ".tmp")
        FileOutputStream(temporary).use { stream ->
            stream.write(archive)
            stream.fd.sync()
        }
        require(temporary.renameTo(target)) { "Could not atomically publish verified automatic backup." }
        // Re-open the published file and verify it from disk before touching older backups.
        TktArchive.inspect(target.readBytes(), TktIdentity.loadTrustedFingerprints(applicationContext))
        // Retention is applied only after the new archive has been written and verified.
        backupDir.listFiles { file -> file.isFile && file.name.startsWith("IRA-ZTE-Auto-") && file.extension == "tkt" }
            .orEmpty()
            .sortedWith(compareByDescending<File> { it.lastModified() }.thenByDescending { it.name })
            .drop(MAX_BACKUPS)
            .forEach { old -> if (!old.delete()) Log.w(TAG, "Could not remove expired backup: ${old.name}") }

        state.edit().putLong(KEY_LAST_SUCCESS, now).putString(KEY_LAST_FILE, target.name).apply()
        Log.i(TAG, "Automatic backup completed and verified: ${target.name}")
        PersistentAndroidDiagnostics.append(applicationContext, "backup", "auto_backup_succeeded", "Automatic backup was written and verified.", "success", mapOf("file_name" to target.name, "size_bytes" to target.length(), "retained_count" to backupDir.listFiles { file -> file.isFile && file.name.startsWith("IRA-ZTE-Auto-") && file.extension == "tkt" }?.size))
        Result.success()
    } catch (error: Exception) {
        Log.e(TAG, "Automatic backup failed.", error)
        PersistentAndroidDiagnostics.append(applicationContext, "backup", "auto_backup_failed", error.javaClass.simpleName + ": " + (error.message ?: "unknown error"), "error", mapOf("attempt" to runAttemptCount))
        if (runAttemptCount < 3) Result.retry() else Result.failure()
        }
    }

    companion object {
        private const val TAG = "TktAutoBackup"
        private const val STATE_PREFS = "ira_tkt_backup_state"
        private const val KEY_LAST_SUCCESS = "last_success_epoch"
        private const val KEY_LAST_FILE = "last_backup"
        private const val DAY_MS = 24L * 60L * 60L * 1000L
        private const val MAX_BACKUPS = 7
        private val DATA_FILES = listOf(
            "config.json", "history.json", "device.json", "keylog.json",
            "data_usage.json", "wan_diagnostics.json"
        )
    }
}

internal object BackupScheduler {
    private const val PERIODIC_NAME = "ira-zte-daily-tkt-backup"
    private const val CATCH_UP_NAME = "ira-zte-tkt-backup-catch-up"

    fun schedule(context: Context) {
        val manager = WorkManager.getInstance(context.applicationContext)
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.NOT_REQUIRED)
            .setRequiresBatteryNotLow(false)
            .build()
        val periodic = PeriodicWorkRequestBuilder<TktAutoBackupWorker>(24, TimeUnit.HOURS)
            .setConstraints(constraints)
            .build()
        manager.enqueueUniquePeriodicWork(PERIODIC_NAME, ExistingPeriodicWorkPolicy.KEEP, periodic)
        val catchUp = OneTimeWorkRequestBuilder<TktAutoBackupWorker>()
            .setConstraints(constraints)
            .build()
        manager.enqueueUniqueWork(CATCH_UP_NAME, ExistingWorkPolicy.KEEP, catchUp)
    }
}
