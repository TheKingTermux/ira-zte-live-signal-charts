package com.thekingtermux.iraztelivesignalcharts

import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.security.SecureRandom
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/**
 * AES-256-GCM envelope compatible with backup_manager.py (TKT schema v1).
 * Passwords and derived keys are never persisted or written to diagnostics.
 */
internal object TktEncryption {
    private val MAGIC = "IRA-TKT-ENC1\n".toByteArray(Charsets.US_ASCII)
    private const val KDF_ITERATIONS = 600_000
    private const val MIN_ITERATIONS = 100_000
    private const val MAX_ITERATIONS = 2_000_000
    private const val MAX_HEADER_BYTES = 4096

    fun encrypt(zipBytes: ByteArray, password: CharArray): ByteArray {
        require(password.size >= 10) { "Password Encrypted Backup minimal 10 karakter." }
        require(zipBytes.size <= TktArchive.MAX_ARCHIVE_BYTES) { "Ukuran backup melebihi batas 64 MB." }
        val inspected = TktArchive.inspect(zipBytes)
        val salt = ByteArray(16).also(SecureRandom()::nextBytes)
        val nonce = ByteArray(12).also(SecureRandom()::nextBytes)
        val key = derive(password, salt, KDF_ITERATIONS)
        try {
            val manifest = JSONObject(inspected.manifest.toString())
            val encryptionHeader = JSONObject()
                .put("algorithm", "AES-256-GCM")
                .put("kdf", "PBKDF2-HMAC-SHA256")
                .put("iterations", KDF_ITERATIONS)
                .put("salt", salt.toHex())
                .put("nonce", nonce.toHex())
            manifest.put("encryption", JSONObject(encryptionHeader.toString()).put("enabled", true))
            val rewritten = rewriteArchive(zipBytes, manifest)
            require(rewritten.size <= TktArchive.MAX_ARCHIVE_BYTES) {
                "Ukuran backup terenkripsi melebihi batas 64 MB."
            }
            val header = JSONObject()
                .put("algorithm", "AES-256-GCM")
                .put("kdf", "PBKDF2-HMAC-SHA256")
                .put("iterations", KDF_ITERATIONS)
                .put("salt", salt.toHex())
                .put("nonce", nonce.toHex())
                .put("public_metadata", publicMetadata(inspected.metadata))
            val headerBytes = header.toString(2).toByteArray(Charsets.UTF_8)
            require(headerBytes.size in 1..MAX_HEADER_BYTES) { "Header enkripsi backup tidak valid." }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
            cipher.updateAAD(MAGIC + headerBytes)
            val ciphertext = cipher.doFinal(rewritten)
            return ByteArrayOutputStream(MAGIC.size + 4 + headerBytes.size + ciphertext.size).apply {
                write(MAGIC)
                write(byteArrayOf(
                    (headerBytes.size ushr 24).toByte(),
                    (headerBytes.size ushr 16).toByte(),
                    (headerBytes.size ushr 8).toByte(),
                    headerBytes.size.toByte()
                ))
                write(headerBytes)
                write(ciphertext)
            }.toByteArray()
        } finally {
            key.fill(0)
            password.fill('\u0000')
        }
    }

    fun decrypt(envelope: ByteArray, password: CharArray): ByteArray {
        require(envelope.size > MAGIC.size + 4 && envelope.size <= TktArchive.MAX_ARCHIVE_BYTES) {
            "Ukuran backup terenkripsi tidak valid."
        }
        require(envelope.copyOfRange(0, MAGIC.size).contentEquals(MAGIC)) {
            "Format backup terenkripsi tidak dikenal."
        }
        require(password.size >= 10) { "Password Encrypted Backup minimal 10 karakter." }
        val offset = MAGIC.size
        val headerLength = ((envelope[offset].toInt() and 0xff) shl 24) or
            ((envelope[offset + 1].toInt() and 0xff) shl 16) or
            ((envelope[offset + 2].toInt() and 0xff) shl 8) or
            (envelope[offset + 3].toInt() and 0xff)
        require(headerLength in 1..MAX_HEADER_BYTES && offset + 4 + headerLength < envelope.size) {
            "Header enkripsi backup tidak valid."
        }
        val headerBytes = envelope.copyOfRange(offset + 4, offset + 4 + headerLength)
        val header = JSONObject(headerBytes.toString(Charsets.UTF_8))
        require(header.optString("algorithm") == "AES-256-GCM" &&
            header.optString("kdf") == "PBKDF2-HMAC-SHA256") { "Algoritma backup tidak didukung." }
        val iterations = header.optInt("iterations", 0)
        require(iterations in MIN_ITERATIONS..MAX_ITERATIONS) {
            "Parameter KDF backup tidak aman atau tidak didukung."
        }
        val salt = header.optString("salt").hexToBytes()
        val nonce = header.optString("nonce").hexToBytes()
        require(salt.size == 16 && nonce.size == 12) { "Parameter salt/nonce backup tidak valid." }
        val key = derive(password, salt, iterations)
        try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
            cipher.updateAAD(MAGIC + headerBytes)
            val plain = try {
                cipher.doFinal(envelope.copyOfRange(offset + 4 + headerLength, envelope.size))
            } catch (_: Exception) {
                throw IllegalArgumentException("Password salah atau autentikasi Encrypted Backup gagal.")
            }
            val inspected = TktArchive.inspect(plain)
            require(header.optJSONObject("public_metadata")?.toString() ==
                publicMetadata(inspected.metadata).toString()) {
                "Metadata publik envelope tidak cocok dengan isi backup."
            }
            val encryption = inspected.manifest.optJSONObject("encryption")
                ?: throw IllegalArgumentException("Metadata enkripsi manifest tidak ditemukan.")
            require(encryption.optBoolean("enabled") &&
                encryption.optString("algorithm") == header.optString("algorithm") &&
                encryption.optString("kdf") == header.optString("kdf") &&
                encryption.optInt("iterations") == iterations &&
                encryption.optString("salt") == header.optString("salt") &&
                encryption.optString("nonce") == header.optString("nonce")) {
                "Header enkripsi dan manifest tidak cocok."
            }
            return plain
        } finally {
            key.fill(0)
            password.fill('\u0000')
        }
    }

    private fun derive(password: CharArray, salt: ByteArray, iterations: Int): ByteArray {
        val spec = PBEKeySpec(password, salt, iterations, 256)
        return try {
            SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
                .generateSecret(spec).encoded
        } finally {
            spec.clearPassword()
        }
    }

    private fun rewriteArchive(raw: ByteArray, updatedManifest: JSONObject): ByteArray {
        val output = ByteArrayOutputStream()
        ZipInputStream(ByteArrayInputStream(raw)).use { input ->
            ZipOutputStream(output).use { zip ->
                while (true) {
                    val old = input.nextEntry ?: break
                    val data = if (old.name == "manifest.json") {
                        updatedManifest.toString(2).toByteArray(Charsets.UTF_8)
                    } else {
                        val buffer = ByteArrayOutputStream()
                        val chunk = ByteArray(8192)
                        while (true) {
                            val count = input.read(chunk)
                            if (count < 0) break
                            buffer.write(chunk, 0, count)
                        }
                        buffer.toByteArray()
                    }
                    val entry = ZipEntry(old.name)
                    if (old.name == "metadata.json") {
                        val crc = java.util.zip.CRC32().apply { update(data) }
                        entry.method = ZipEntry.STORED
                        entry.size = data.size.toLong()
                        entry.compressedSize = data.size.toLong()
                        entry.crc = crc.value
                    }
                    zip.putNextEntry(entry)
                    zip.write(data)
                    zip.closeEntry()
                    input.closeEntry()
                }
            }
        }
        return output.toByteArray()
    }

    private fun publicMetadata(metadata: JSONObject): JSONObject {
        val result = JSONObject()
        listOf("schema", "schema_version", "author", "owner", "title", "subject",
            "created", "modified", "keywords", "copyright", "archive_id").forEach { key ->
            if (metadata.has(key)) result.put(key, metadata.get(key))
        }
        val signature = metadata.optJSONObject("signature") ?: JSONObject()
        result.put("signature", JSONObject()
            .put("status", signature.optString("status", "unsigned"))
            .put("algorithm", signature.opt("algorithm") ?: JSONObject.NULL)
            .put("signer", signature.opt("signer") ?: JSONObject.NULL)
            .put("verified_at", signature.opt("verified_at") ?: JSONObject.NULL))
        result.put("trust", JSONObject()
            .put("status", if (signature.optString("status", "unsigned") == "unsigned") "not_applicable" else "unknown")
            .put("authority", JSONObject.NULL)
            .put("reason", "Encrypted envelope metadata is not trusted until AES-GCM authentication succeeds."))
        return result
    }

    private fun ByteArray.toHex(): String = joinToString("") { "%02x".format(it) }
    private fun String.hexToBytes(): ByteArray {
        require(length % 2 == 0 && matches(Regex("[0-9a-fA-F]*"))) { "Parameter hex enkripsi tidak valid." }
        return chunked(2).map { it.toInt(16).toByte() }.toByteArray()
    }
}
