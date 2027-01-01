package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import org.json.JSONObject
import java.security.MessageDigest

/** Canonical APK metadata reader with independent installed-signer verification. */
object ArtifactMetadataInspector {
    fun inspect(context: Context): JSONObject {
        val metadata = runCatching {
            context.assets.open("artifact-metadata.json").bufferedReader(Charsets.UTF_8).use {
                JSONObject(it.readText())
            }
        }.getOrElse {
            return JSONObject().put("signature_status", "unsupported")
                .put("trust_status", "unknown").put("error", it.javaClass.simpleName)
        }
        if (metadata.optString("schema") != "org.thekingtermux.artifact-metadata" ||
            metadata.optInt("schema_version", -1) != 1 ||
            listOf("author", "owner", "title", "subject", "created", "modified",
                "keywords", "copyright", "archive_id", "signature", "trust").any { !metadata.has(it) }) {
            return JSONObject().put("signature_status", "unsupported")
                .put("trust_status", "unknown").put("error", "metadata_schema_invalid")
        }
        val signerDigest = runCatching {
            val info = if (Build.VERSION.SDK_INT >= 28) {
                context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
            } else {
                @Suppress("DEPRECATION")
                context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES)
            }
            val signatures = if (Build.VERSION.SDK_INT >= 28) info.signingInfo?.apkContentsSigners else {
                @Suppress("DEPRECATION")
                info.signatures
            } ?: emptyArray()
            require(signatures.isNotEmpty()) { "No APK signer certificate" }
            val digest = MessageDigest.getInstance("SHA-256")
            digest.digest(signatures.first().toByteArray()).joinToString("") { "%02x".format(it) }
        }
        val expected = metadata.optJSONObject("signature")?.optString("signer").orEmpty()
            .lowercase().replace(":", "")
        val actualSigner = signerDigest.getOrNull()
        val signatureStatus = when {
            signerDigest.isFailure -> "unknown"
            expected.isBlank() -> "present-unverified"
            actualSigner.equals(expected, ignoreCase = true) -> "valid"
            else -> "invalid"
        }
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
            .put("signature_status", signatureStatus)
            .put("signer_sha256", signerDigest.getOrNull() ?: JSONObject.NULL)
            .put("trust_status", "unknown")
            .put("trust_reason", "Signature is verified against the embedded signer identity; publisher trust requires an independent trust anchor.")
    }
}
