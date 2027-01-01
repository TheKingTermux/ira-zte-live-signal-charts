package com.thekingtermux.iraztelivesignalcharts

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.bouncycastle.crypto.AsymmetricCipherKeyPair
import org.bouncycastle.crypto.generators.Ed25519KeyPairGenerator
import org.bouncycastle.crypto.params.Ed25519KeyGenerationParameters
import org.bouncycastle.crypto.params.Ed25519PrivateKeyParameters
import org.bouncycastle.crypto.params.Ed25519PublicKeyParameters
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Android personal Ed25519 identity. Private key bytes are only persisted encrypted by Android Keystore. */
internal object TktIdentity {
    private const val PREFS = "ira_tkt_identity"
    private const val KEY_ALIAS = "ira_tkt_personal_identity_storage_v1"
    private const val KEY_IV = "private_key_iv"
    private const val KEY_CIPHER = "private_key_ciphertext"
    private const val KEY_PUBLIC = "public_key"
    private const val KEY_FINGERPRINT = "fingerprint"
    private const val KEY_NAME = "display_name"

    fun loadOrCreate(context: Context): TktSignature.SigningIdentity {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val publicHex = prefs.getString(KEY_PUBLIC, null)
        val fingerprint = prefs.getString(KEY_FINGERPRINT, null)
        val ivText = prefs.getString(KEY_IV, null)
        val encryptedText = prefs.getString(KEY_CIPHER, null)
        if (!publicHex.isNullOrBlank() && !fingerprint.isNullOrBlank() &&
            !ivText.isNullOrBlank() && !encryptedText.isNullOrBlank()) {
            val public = publicHex.hex()
            require(public.size == 32 && sha256(public) == fingerprint) { "Metadata identitas TKT lokal rusak." }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, storageKey(context),
                GCMParameterSpec(128, Base64.decode(ivText, Base64.NO_WRAP)))
            val private = cipher.doFinal(Base64.decode(encryptedText, Base64.NO_WRAP))
            require(private.size == 32) { "Kunci privat identitas TKT tidak valid." }
            return TktSignature.SigningIdentity(
                prefs.getString(KEY_NAME, "Android Personal") ?: "Android Personal",
                fingerprint, public, private
            )
        }
        return create(context, prefs)
    }

    fun exportPublicIdentity(context: Context): JSONObject {
        val identity = loadOrCreate(context)
        return try {
            JSONObject()
                .put("schema", "org.thekingtermux.tkt-personal-identity")
                .put("version", 1)
                .put("display_name", identity.displayName.take(120))
                .put("identity_type", "personal")
                .put("algorithm", "Ed25519")
                .put("fingerprint", identity.fingerprint)
                .put("public_key", identity.publicKey.toHex())
        } finally {
            identity.privateKey.fill(0)
        }
    }

    fun loadTrustedFingerprints(context: Context): Set<String> {
        val file = File(context.filesDir, "trusted_publishers.json")
        val trusted = mutableSetOf(TktSignature.OFFICIAL_FINGERPRINT)
        try {
            if (file.isFile) {
                val publishers = JSONObject(file.readText(Charsets.UTF_8)).optJSONArray("publishers")
                    ?: throw IllegalArgumentException("Daftar publisher pada trust store tidak valid.")
                for (index in 0 until publishers.length()) {
                    val item = publishers.optJSONObject(index) ?: continue
                    val fingerprint = item.optString("fingerprint").lowercase().replace(":", "")
                    if (fingerprint.matches(Regex("[0-9a-f]{64}"))) trusted.add(fingerprint)
                }
            }
        } catch (error: Exception) {
            throw IllegalArgumentException("Trust store rusak; identitas tidak akan dipercaya.", error)
        }
        // The current installation's own identity is trusted locally, matching the
        // Windows include_local_identity behavior. Other personal publishers still
        // require an explicit fingerprint trust action.
        val local = loadOrCreate(context)
        try {
            trusted.add(local.fingerprint)
        } finally {
            local.privateKey.fill(0)
        }
        return trusted
    }

    fun trustPublicIdentity(context: Context, raw: String): JSONObject {
        require(raw.toByteArray(Charsets.UTF_8).size <= 64 * 1024) { "File identitas publik terlalu besar." }
        val source = JSONObject(raw)
        require(source.optString("schema") == "org.thekingtermux.tkt-personal-identity" &&
            source.optString("algorithm") == "Ed25519") { "Format public identity tidak didukung." }
        val public = source.optString("public_key").hex()
        require(public.size == 32) { "Public key Ed25519 tidak valid." }
        val fingerprint = sha256(public)
        require(fingerprint == source.optString("fingerprint").lowercase()) { "Fingerprint public identity tidak cocok." }
        if (source.optString("identity_type") == "official") {
            require(fingerprint == TktSignature.OFFICIAL_FINGERPRINT) { "Identitas official tidak cocok dengan publisher pin." }
            return JSONObject().put("trusted", true).put("pinned", true).put("fingerprint", fingerprint)
        }
        trustFingerprint(context, fingerprint, source.optString("display_name", "Personal"))
        return JSONObject().put("trusted", true).put("pinned", false).put("fingerprint", fingerprint)
    }

    fun trustFingerprint(context: Context, fingerprintValue: String, labelValue: String): Boolean {
        val fingerprint = fingerprintValue.lowercase().replace(":", "").trim()
        val label = labelValue.trim().take(120)
        require(fingerprint.matches(Regex("[0-9a-f]{64}"))) { "Fingerprint harus berupa 64 karakter hex SHA-256." }
        require(fingerprint != TktSignature.OFFICIAL_FINGERPRINT) { "Publisher resmi sudah dipin dan tidak perlu ditambahkan." }
        require(label.isNotBlank()) { "Label identitas wajib diisi." }
        val file = File(context.filesDir, "trusted_publishers.json")
        val root = if (file.isFile) JSONObject(file.readText(Charsets.UTF_8)) else
            JSONObject().put("schema", "org.thekingtermux.trusted-publishers").put("version", 1).put("publishers", org.json.JSONArray())
        require(root.optString("schema") == "org.thekingtermux.trusted-publishers") { "Skema trust store tidak valid." }
        val current = root.optJSONArray("publishers") ?: org.json.JSONArray()
        val updated = org.json.JSONArray()
        for (index in 0 until current.length()) {
            val item = current.optJSONObject(index) ?: continue
            if (item.optString("fingerprint").lowercase().replace(":", "") != fingerprint) updated.put(item)
        }
        updated.put(JSONObject().put("fingerprint", fingerprint).put("label", label))
        root.put("publishers", updated)
        writeAtomic(file, root.toString(2).toByteArray(Charsets.UTF_8))
        return true
    }

    fun revokeFingerprint(context: Context, fingerprintValue: String): Boolean {
        val fingerprint = fingerprintValue.lowercase().replace(":", "").trim()
        require(fingerprint != TktSignature.OFFICIAL_FINGERPRINT) { "Identitas publisher resmi yang dipin aplikasi tidak dapat dicabut." }
        val file = File(context.filesDir, "trusted_publishers.json")
        if (!file.isFile) return false
        val root = JSONObject(file.readText(Charsets.UTF_8))
        require(root.optString("schema") == "org.thekingtermux.trusted-publishers") { "Skema trust store tidak valid." }
        val current = root.optJSONArray("publishers") ?: org.json.JSONArray()
        val updated = org.json.JSONArray()
        var removed = false
        for (index in 0 until current.length()) {
            val item = current.optJSONObject(index) ?: continue
            if (item.optString("fingerprint").lowercase().replace(":", "") == fingerprint) removed = true
            else updated.put(item)
        }
        if (removed) {
            root.put("publishers", updated)
            writeAtomic(file, root.toString(2).toByteArray(Charsets.UTF_8))
        }
        return removed
    }

    fun identityStatus(context: Context): JSONObject {
        val identity = loadOrCreate(context)
        try {
            val identities = org.json.JSONArray()
                .put(JSONObject().put("display_name", "TheKingTermux").put("identity_type", "official")
                    .put("fingerprint", TktSignature.OFFICIAL_FINGERPRINT).put("pinned", true))
                .put(JSONObject().put("display_name", identity.displayName).put("identity_type", "personal")
                    .put("fingerprint", identity.fingerprint).put("self", true).put("pinned", false))
            val file = File(context.filesDir, "trusted_publishers.json")
            if (file.isFile) {
                val publishers = JSONObject(file.readText(Charsets.UTF_8)).optJSONArray("publishers") ?: org.json.JSONArray()
                for (index in 0 until publishers.length()) {
                    val item = publishers.optJSONObject(index) ?: continue
                    identities.put(JSONObject().put("display_name", item.optString("label", "Personal"))
                        .put("identity_type", "personal").put("fingerprint", item.optString("fingerprint"))
                        .put("pinned", false).put("self", item.optString("fingerprint") == identity.fingerprint))
                }
            }
            return JSONObject().put("identity", JSONObject().put("display_name", identity.displayName)
                .put("identity_type", "personal").put("fingerprint", identity.fingerprint)
                .put("algorithm", "Ed25519"))
                .put("trusted_publishers", identities)
        } finally {
            identity.privateKey.fill(0)
        }
    }

    private fun writeAtomic(file: File, bytes: ByteArray) {
        val temp = File(file.parentFile, file.name + ".tmp")
        FileOutputStream(temp).use { stream -> stream.write(bytes); stream.fd.sync() }
        if (file.exists()) require(file.delete()) { "Tidak dapat mengganti trust store." }
        require(temp.renameTo(file)) { "Tidak dapat menyimpan trust store." }
    }

    private fun create(context: Context, prefs: android.content.SharedPreferences): TktSignature.SigningIdentity {
        val generator = Ed25519KeyPairGenerator()
        generator.init(Ed25519KeyGenerationParameters(SecureRandom()))
        val pair: AsymmetricCipherKeyPair = generator.generateKeyPair()
        val private = pair.private as Ed25519PrivateKeyParameters
        val public = pair.public as Ed25519PublicKeyParameters
        val privateBytes = private.encoded
        val publicBytes = public.encoded
        val fingerprint = sha256(publicBytes)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, storageKey(context))
        val encrypted = cipher.doFinal(privateBytes)
        val saved = prefs.edit()
            .putString(KEY_IV, Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .putString(KEY_CIPHER, Base64.encodeToString(encrypted, Base64.NO_WRAP))
            .putString(KEY_PUBLIC, publicBytes.toHex())
            .putString(KEY_FINGERPRINT, fingerprint)
            .putString(KEY_NAME, "Android Personal")
            .commit()
        require(saved) { "Gagal menyimpan identitas TKT ke secure storage." }
        return TktSignature.SigningIdentity("Android Personal", fingerprint, publicBytes, privateBytes)
    }

    private fun storageKey(context: Context): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(
            KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        ).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true)
            .setKeySize(256)
            .build())
        return generator.generateKey()
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).toHex()

    private fun ByteArray.toHex(): String = joinToString("") { "%02x".format(it) }
    private fun String.hex(): ByteArray {
        require(length % 2 == 0 && matches(Regex("[0-9a-fA-F]*"))) { "Hex identitas tidak valid." }
        return chunked(2).map { it.toInt(16).toByte() }.toByteArray()
    }
}
