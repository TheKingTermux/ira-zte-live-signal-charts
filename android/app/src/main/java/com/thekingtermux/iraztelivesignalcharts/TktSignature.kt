package com.thekingtermux.iraztelivesignalcharts

import org.bouncycastle.crypto.params.Ed25519PublicKeyParameters
import org.bouncycastle.crypto.signers.Ed25519Signer
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest

/** Verifies TKT Ed25519 archive signatures; validity and publisher trust remain separate. */
internal object TktSignature {
    const val FORMAT = "tkt-ed25519-v1"
    const val OFFICIAL_FINGERPRINT = "3913d3f1254af11e621f17807815e9d482454ab8270381c5eb40dd3f010a9df7"

    data class Result(val status: String, val valid: Boolean, val trusted: Boolean, val fingerprint: String? = null, val reason: String? = null, val diagnostics: Map<String, Any?> = emptyMap())
    data class SigningIdentity(val displayName: String, val fingerprint: String, val publicKey: ByteArray, val privateKey: ByteArray)

    fun create(metadata: JSONObject, manifest: JSONObject, identity: SigningIdentity): JSONObject {
        try {
            val signer = Ed25519Signer()
            signer.init(true, org.bouncycastle.crypto.params.Ed25519PrivateKeyParameters(identity.privateKey, 0))
            val payload = signaturePayload(metadata, manifest)
            signer.update(payload, 0, payload.size)
            return JSONObject()
                .put("format", FORMAT)
                .put("algorithm", "Ed25519")
                .put("signer_fingerprint", identity.fingerprint)
                .put("public_key", identity.publicKey.hex())
                .put("signature", signer.generateSignature().hex())
        } finally {
            identity.privateKey.fill(0)
        }
    }

    fun verify(metadata: JSONObject, manifest: JSONObject, signature: JSONObject?, trustedFingerprints: Set<String> = emptySet()): Result {
        val diagnostics = linkedMapOf<String, Any?>(
            "metadata_field_count" to metadata.length(),
            "manifest_field_count" to manifest.length(),
            "signature_present" to (signature != null)
        )
        if (signature == null) return Result("unsigned", false, false,
            reason = "Archive tidak memiliki signature.", diagnostics = diagnostics)
        var stage = "signature_format"
        return try {
            require(signature.optString("format") == FORMAT && signature.optString("algorithm") == "Ed25519") {
                "Format atau algoritma signature tidak dikenal."
            }
            stage = "decode_keys"
            val publicKey = signature.optString("public_key").hex()
            val signed = signature.optString("signature").hex()
            diagnostics["public_key_length_bytes"] = publicKey.size
            diagnostics["signature_length_bytes"] = signed.size
            require(publicKey.size == 32 && signed.size == 64) { "Panjang public key atau signature tidak valid." }

            stage = "fingerprint"
            val fingerprint = MessageDigest.getInstance("SHA-256").digest(publicKey).hex()
            diagnostics["computed_fingerprint"] = fingerprint
            diagnostics["signature_fingerprint_matches"] = fingerprint == signature.optString("signer_fingerprint")
            require(fingerprint == signature.optString("signer_fingerprint")) { "Fingerprint public key tidak cocok." }
            val signerMetadata = metadata.optJSONObject("signer")
            if (signerMetadata != null) {
                val declared = signerMetadata.optString("fingerprint").lowercase().replace(":", "")
                diagnostics["metadata_fingerprint_matches"] = declared == fingerprint
                require(declared == fingerprint) { "Fingerprint signer metadata tidak cocok." }
                val identityType = signerMetadata.optString("identity_type")
                diagnostics["identity_type"] = identityType
                require(identityType == "official" || identityType == "personal") { "Jenis signing identity tidak dikenal." }
                if (identityType == "official") {
                    require(fingerprint == OFFICIAL_FINGERPRINT) { "Metadata mengklaim publisher resmi tetapi fingerprint bukan kunci resmi." }
                }
            }

            stage = "canonical_payload"
            val signedManifest = JSONObject(manifest.toString()).apply { remove("encryption") }
            val canonicalMetadata = canonical(metadata).toByteArray(Charsets.UTF_8)
            val canonicalManifest = canonical(signedManifest).toByteArray(Charsets.UTF_8)
            val payload = "IRA-TKT-SIGNED-METADATA\u0000".toByteArray(Charsets.UTF_8) +
                canonicalMetadata + byteArrayOf(0) + canonicalManifest
            diagnostics["metadata_canonical_sha256"] = sha256(canonicalMetadata)
            diagnostics["manifest_canonical_sha256"] = sha256(canonicalManifest)
            diagnostics["payload_sha256"] = sha256(payload)
            diagnostics["metadata_canonical_length_bytes"] = canonicalMetadata.size
            diagnostics["manifest_canonical_length_bytes"] = canonicalManifest.size
            diagnostics["payload_length_bytes"] = payload.size
            diagnostics["manifest_encryption_excluded"] = !signedManifest.has("encryption")

            stage = "ed25519_verify"
            val verifier = Ed25519Signer()
            verifier.init(false, Ed25519PublicKeyParameters(publicKey, 0))
            verifier.update(payload, 0, payload.size)
            val valid = verifier.verifySignature(signed)
            diagnostics["ed25519_valid"] = valid
            require(valid) { "Signature Ed25519 tidak valid." }
            val trusted = fingerprint == OFFICIAL_FINGERPRINT || fingerprint in trustedFingerprints
            diagnostics["publisher_trusted"] = trusted
            Result(if (trusted) "trusted" else "valid_untrusted", true, trusted, fingerprint,
                diagnostics = diagnostics)
        } catch (error: Exception) {
            diagnostics["failure_stage"] = stage
            diagnostics["failure_type"] = error.javaClass.simpleName
            Result("invalid", false, false, reason = error.message ?: "Verifikasi signature gagal.",
                diagnostics = diagnostics)
        }
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    private fun signaturePayload(metadata: JSONObject, manifest: JSONObject): ByteArray {
        val signedManifest = JSONObject(manifest.toString())
        signedManifest.remove("encryption")
        return "IRA-TKT-SIGNED-METADATA\u0000".toByteArray(Charsets.UTF_8) +
            canonical(metadata).toByteArray(Charsets.UTF_8) + byteArrayOf(0) +
            canonical(signedManifest).toByteArray(Charsets.UTF_8)
    }

    /**
     * Match Python json.dumps(..., ensure_ascii=False, sort_keys=True,
     * separators=(",", ":")) byte-for-byte. Android JSONObject.quote escapes
     * forward slashes as \\/ on supported platform versions, while Python
     * leaves them unescaped. The artifact metadata schema URI contains a slash,
     * so that single extra byte invalidates otherwise-correct Ed25519 signatures.
     */
    private fun canonicalString(value: String): String =
        JSONObject.quote(value).replace("\\\\/", "/")

    private fun canonical(value: Any?): String = when (value) {
        null, JSONObject.NULL -> "null"
        is JSONObject -> {
            val keys = mutableListOf<String>()
            val iterator = value.keys()
            while (iterator.hasNext()) keys.add(iterator.next())
            keys.sorted().joinToString(",", "{", "}") { key ->
                canonicalString(key) + ":" + canonical(value.get(key))
            }
        }
        is JSONArray -> (0 until value.length()).joinToString(",", "[", "]") { index -> canonical(value.get(index)) }
        is String -> canonicalString(value)
        is Boolean, is Number -> value.toString()
        else -> canonicalString(value.toString())
    }

    private fun String.hex(): ByteArray {
        require(length % 2 == 0 && matches(Regex("[0-9a-fA-F]*"))) { "Nilai hex signature tidak valid." }
        return chunked(2).map { it.toInt(16).toByte() }.toByteArray()
    }

    private fun ByteArray.hex(): String = joinToString("") { "%02x".format(it) }
}
