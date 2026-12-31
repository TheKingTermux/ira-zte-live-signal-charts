package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import org.json.JSONObject
import java.security.MessageDigest

/**
 * Loads the canonical metadata asset and independently checks the installed APK signer.
 * Signature validity is reported separately from publisher trust; first-install trust
 * cannot be inferred from a self-reported metadata field.
 */
object ArtifactMetadataInspector {
    fun inspect(context: Context): JSONObject {
        val metadata = runCatching {
            context.assets.open("artifact-metadata.json").bufferedReader(Charsets.UTF_8).use {
                JSONObject(it.readText())
            }
        }.getOrElse {
            return JSONObject()
                .put("signature_status", "unsupported")
                .put("trust_status", "unknown")
                .put("error", it.javaClass.simpleName)
        }

        val signerDigest = runCatching {
            val packageInfo = if (Build.VERSION.SDK_INT >= 28) {
                context.packageManager.getPackageInfo(
                    context.packageName,
                    PackageManager.GET_SIGNING_CERTIFICATES
                )
            } else {
                @Suppress("DEPRECATION")
                context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES)
            }
            val signatures = if (Build.VERSION.SDK_INT >= 28) {
                packageInfo.signingInfo?.apkContentsSigners
            } else {
                @Suppress("DEPRECATION")
                packageInfo.signatures
            } ?: emptyArray()
            require(signatures.isNotEmpty()) { "No APK signer certificate" }
            val digest = MessageDigest.getInstance("SHA-256")
            signatures.first().toByteArray().let(digest::digest).joinToString("") { "%02x".format(it) }
        }

        val metadataSigner = metadata.optJSONObject("signature")?.optString("signer").orEmpty()
            .lowercase().replace(":", "")
        val valid = signerDigest.isSuccess && metadataSigner.isNotBlank() &&
            signerDigest.getOrNull()?.equals(metadataSigner, ignoreCase = true) == true
        return JSONObject()
            .put("schema", metadata.optString("schema"))
            .put("schema_version", metadata.optInt("schema_version"))
            .put("author", metadata.optString("author"))
            .put("owner", metadata.optString("owner"))
            .put("title", metadata.optString("title"))
            .put("subject", metadata.optString("subject"))
            .put("created", metadata.optString("created"))
            .put("modified", metadata.optString("modified"))
            .put("keywords", metadata.optJSONArray("keywords") ?: org.json.JSONArray())
            .put("copyright", metadata.optString("copyright"))
            .put("archive_id", metadata.optString("archive_id"))
            .put("signature_status", if (valid) "valid" else "invalid")
            .put("signer_sha256", signerDigest.getOrNull() ?: JSONObject.NULL)
            .put("trust_status", "unknown")
            .put("trust_reason", "APK signer is verified against its metadata, but publisher trust requires an independent trust anchor.")
    }
}
