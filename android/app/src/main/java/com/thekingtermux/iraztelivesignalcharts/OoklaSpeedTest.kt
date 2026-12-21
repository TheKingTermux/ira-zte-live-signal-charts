package com.thekingtermux.iraztelivesignalcharts

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong

/**
 * Speed test "pure Ookla" (tanpa Cloudflare): memilih server Ookla terdekat lewat daftar server speedtest.net,
 * mengukur latensi (latency.txt), lalu download (random4000x4000.jpg) dan upload (upload.php) dengan banyak koneksi
 * paralel yang mengalir terus, hanya lewat HTTPS. Kecepatan dihitung dari byte yang benar-benar lewat (jendela geser
 * 1 detik, setelah masa pemanasan TCP). Hasil tiap tahap tersedia segera setelah tahap itu selesai.
 *
 * Status dibaca halaman lewat status() (JSON, bentuknya sama dengan mesin speed test desktop). Setiap penolakan/error
 * server dicatat lengkap di ErrorLog (URL, status, header, cuplikan isi) untuk diekspor ke debug JSON.
 */
class OoklaSpeedTest(private val errorLog: ErrorLog) {

    private class Server(val host: String, val name: String, val sponsor: String, val id: String) {
        val label: String get() = if (sponsor.isNotEmpty()) "Ookla · $sponsor — $name" else "Ookla · $host"
        val base: String get() = "https://$host/speedtest/"
    }

    private class Cancelled : Exception()
    private class PhaseFailure(message: String) : Exception(message)
    private class Rejected(message: String) : Exception(message)

    private class Control(val serverCount: Int) {
        val stop = AtomicBoolean(false)
        val bytes = AtomicLong(0)
        val targetIndex = AtomicInteger(0)
        val bytesByTarget = ConcurrentHashMap<Int, AtomicLong>()
        val errors: MutableList<String> = Collections.synchronizedList(ArrayList<String>())
        val attempts: MutableList<String> = Collections.synchronizedList(ArrayList<String>())
        @Volatile var changedAt: Long = System.nanoTime()

        fun counterFor(index: Int): AtomicLong {
            var counter = bytesByTarget[index]
            if (counter == null) {
                bytesByTarget.putIfAbsent(index, AtomicLong(0))
                counter = bytesByTarget[index]
            }
            return counter!!
        }

        fun advance(from: Int, summary: String) {
            if (targetIndex.compareAndSet(from, from + 1)) {
                attempts.add(summary)
                changedAt = System.nanoTime()
            }
        }

        fun exhausted(): Boolean = targetIndex.get() >= serverCount
        fun hasNext(): Boolean = targetIndex.get() + 1 < serverCount
    }

    companion object {
        const val SERVER_LIST_URL = "https://www.speedtest.net/api/js/servers?engine=js&https_functional=true&limit=10"
        const val USER_AGENT = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"
        const val CONNECTIONS = 16
        const val UPLOAD_BYTES = 8 * 1024 * 1024
        const val PHASE_SECONDS = 12.0
        const val WARMUP_SECONDS = 2.0
        const val SAMPLE_MS = 200L
        const val WINDOW_SECONDS = 1.0
        const val LATENCY_SAMPLES = 10
        const val NO_DATA_SECONDS = 5.0
        const val CANDIDATES = 3
        const val KEEP = 2
        const val CACHE_MS = 600_000L
    }

    private val lock = Any()
    @Volatile private var cancelFlag = false
    private var worker: Thread? = null
    private var runId = 0
    private var running = false
    private var phase = "idle"
    private var message = ""
    private var error: String? = null
    private var elapsed = 0.0
    private var progress = 0.0
    private val servers = linkedMapOf<String, String?>("latency" to null, "download" to null, "upload" to null)
    private val current = linkedMapOf<String, Double?>("latency" to null, "download" to null, "upload" to null)
    private val samples = linkedMapOf<String, MutableList<DoubleArray>>(
        "latency" to ArrayList<DoubleArray>(), "download" to ArrayList<DoubleArray>(), "upload" to ArrayList<DoubleArray>())
    private val results = linkedMapOf<String, JSONObject?>("latency" to null, "download" to null, "upload" to null)
    private val phaseErrors = linkedMapOf<String, String>()
    private val uploadChunk: ByteArray = ByteArray(64 * 1024).also { java.util.Random().nextBytes(it) }
    private var cache: List<Server>? = null
    private var cachedAt = 0L
    private var nonceCounter = 0L

    // ------------------------------------------------------------------ kendali & status
    fun start(): String {
        synchronized(lock) {
            if (running) return JSONObject().put("success", false).put("error", "Speed test sedang berjalan.").toString()
            runId++
            running = true
            cancelFlag = false
            phase = "idle"; message = "Mencari server Ookla terdekat…"; error = null; elapsed = 0.0; progress = 0.0
            for (key in listOf("latency", "download", "upload")) {
                servers[key] = null; current[key] = null; samples[key]!!.clear(); results[key] = null
            }
            phaseErrors.clear()
            val id = runId
            worker = Thread { runTest(id) }.also { it.isDaemon = true; it.start() }
            return JSONObject().put("success", true).put("run_id", id).toString()
        }
    }

    fun cancel(): String {
        cancelFlag = true
        return JSONObject().put("success", true).toString()
    }

    fun status(): String {
        synchronized(lock) {
            val out = JSONObject()
            out.put("run_id", runId).put("running", running).put("phase", phase).put("message", message)
            out.put("error", error ?: JSONObject.NULL).put("elapsed", elapsed).put("progress", progress)
            out.put("server", servers["download"] ?: servers["latency"] ?: "")
            val serversJson = JSONObject(); val currentJson = JSONObject(); val resultsJson = JSONObject(); val samplesJson = JSONObject()
            for (key in listOf("latency", "download", "upload")) {
                serversJson.put(key, servers[key] ?: JSONObject.NULL)
                currentJson.put(key, current[key] ?: JSONObject.NULL)
                resultsJson.put(key, results[key] ?: JSONObject.NULL)
                val array = JSONArray()
                for (point in samples[key]!!) array.put(JSONArray().put(point[0]).put(point[1]))
                samplesJson.put(key, array)
            }
            out.put("servers", serversJson).put("current", currentJson).put("results", resultsJson).put("samples", samplesJson)
            val errorsJson = JSONObject()
            for ((key, value) in phaseErrors) errorsJson.put(key, value)
            out.put("phase_errors", errorsJson)
            return out.toString()
        }
    }

    private fun checkCancel() { if (cancelFlag) throw Cancelled() }

    private fun setMessage(text: String, newPhase: String? = null) {
        synchronized(lock) { message = text; if (newPhase != null) phase = newPhase }
    }

    private fun span(kind: String): DoubleArray = when (kind) {
        "latency" -> doubleArrayOf(0.0, 0.1)
        "download" -> doubleArrayOf(0.1, 0.45)
        else -> doubleArrayOf(0.55, 0.45)
    }

    private fun addSample(kind: String, t: Double, value: Double, fraction: Double) {
        synchronized(lock) {
            val list = samples[kind]!!
            list.add(doubleArrayOf(Math.round(t * 100) / 100.0, Math.round(value * 100) / 100.0))
            if (list.size > 400) list.removeAt(0)
            current[kind] = Math.round(value * 100) / 100.0
            elapsed = Math.round(t * 100) / 100.0
            val range = span(kind)
            progress = Math.min(1.0, range[0] + range[1] * Math.min(1.0, fraction))
        }
    }

    private fun setResult(kind: String, result: JSONObject, server: String?) {
        synchronized(lock) {
            result.put("server", server ?: JSONObject.NULL)
            results[kind] = result
            servers[kind] = server
            current[kind] = result.optDouble("avg")
            val range = span(kind)
            progress = range[0] + range[1]
        }
    }

    private fun finish(newPhase: String, text: String, err: String?) {
        synchronized(lock) {
            running = false; phase = newPhase; message = text; error = err
            if (newPhase == "done") progress = 1.0
        }
    }

    // ------------------------------------------------------------------ orkestrasi
    private fun runTest(id: Int) {
        val t0 = System.nanoTime()
        try {
            val candidates = discover()
            if (candidates.isEmpty()) {
                throw PhaseFailure("Tidak ada server Ookla yang bisa dihubungi. Periksa koneksi internet, atau coba lagi nanti. " +
                    "Detail teknis ikut tersimpan di debug JSON.")
            }
            val phases = listOf<Pair<String, () -> Unit>>(
                "latency" to { phaseLatency(candidates, t0) },
                "download" to { phaseStream("download", candidates, t0) },
                "upload" to { phaseStream("upload", candidates, t0) },
            )
            for ((kind, runner) in phases) {
                checkCancel()
                try {
                    runner()
                } catch (failure: PhaseFailure) {
                    synchronized(lock) { phaseErrors[kind] = failure.message ?: "gagal" }
                    errorLog.add("speed_test", "${kind}_failed", failure.message ?: "gagal", dedupeKey = "speed_failed:$kind:${(failure.message ?: "").take(120)}")
                }
            }
            val snapshot = synchronized(lock) { Pair(HashMap(phaseErrors), results.values.any { it != null }) }
            if (snapshot.first.isNotEmpty() && !snapshot.second) finish("error", "Speed test gagal.", snapshot.first.values.joinToString("; "))
            else if (snapshot.first.isNotEmpty()) finish("done", "Selesai (sebagian tahap gagal).", snapshot.first.values.joinToString("; "))
            else finish("done", "Selesai.", null)
        } catch (c: Cancelled) {
            finish("cancelled", "Dibatalkan.", null)
        } catch (f: PhaseFailure) {
            finish("error", "Speed test dihentikan.", f.message)
        } catch (e: Exception) {
            errorLog.add("speed_test", "run", "${e.javaClass.simpleName}: ${e.message}", dedupeKey = "speed_run:${e.javaClass.simpleName}:${(e.message ?: "").take(80)}")
            finish("error", "Speed test gagal.", "${e.javaClass.simpleName}: ${e.message}")
        }
    }

    // ------------------------------------------------------------------ koneksi & pencatatan
    private fun nonce(): String {
        synchronized(lock) { nonceCounter++; return "${System.currentTimeMillis()}.$nonceCounter" }
    }

    private fun openConnection(url: URL, method: String, timeoutMs: Int = 8000): HttpURLConnection {
        val connection = url.openConnection() as HttpURLConnection
        connection.requestMethod = method
        connection.connectTimeout = 5000
        connection.readTimeout = timeoutMs
        connection.useCaches = false
        connection.setRequestProperty("User-Agent", USER_AGENT)
        connection.setRequestProperty("Accept", "*/*")
        connection.setRequestProperty("Accept-Language", "en-US,en;q=0.9")
        connection.setRequestProperty("Origin", "https://www.speedtest.net")
        connection.setRequestProperty("Referer", "https://www.speedtest.net/")
        connection.setRequestProperty("Cache-Control", "no-cache")
        return connection
    }

    private fun headersOf(connection: HttpURLConnection): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        for ((key, value) in connection.headerFields) {
            if (key != null) out[key.lowercase()] = value.joinToString(", ")
        }
        return out
    }

    private fun bodySnippet(connection: HttpURLConnection): String {
        return try {
            val stream = connection.errorStream ?: return ""
            val bytes = stream.use { it.readBytes() }
            String(bytes, 0, Math.min(bytes.size, 512), Charsets.UTF_8)
        } catch (e: Exception) { "" }
    }

    /** Catat penolakan HTTP lengkap; mengembalikan ringkasan untuk daftar percobaan. */
    private fun recordHttp(kind: String, worker: Int, server: Server?, method: String, url: URL, connection: HttpURLConnection, code: Int): String {
        val label = server?.label ?: "speedtest.net"
        errorLog.add("speed_test", kind, "HTTP $code dari $label",
            mapOf("phase" to kind, "server" to label, "method" to method, "url" to url.toString(), "status" to code,
                "reason" to (connection.responseMessage ?: ""), "response_headers" to headersOf(connection),
                "body_snippet" to bodySnippet(connection), "connection" to worker),
            dedupeKey = "speed:$kind:$label:$code")
        return "$label HTTP $code"
    }

    private fun recordException(kind: String, worker: Int, server: Server?, url: String?, e: Exception) {
        val label = server?.label ?: "speedtest.net"
        errorLog.add("speed_test", kind, "${e.javaClass.simpleName}: ${e.message}",
            mapOf("phase" to kind, "server" to label, "url" to url, "exception" to e.javaClass.simpleName, "error" to e.message, "connection" to worker),
            dedupeKey = "speed:$kind:$label:${e.javaClass.simpleName}:${(e.message ?: "").take(80)}")
    }

    // ------------------------------------------------------------------ pemilihan server
    private fun probeMs(server: Server): Double? {
        val values = ArrayList<Double>()
        return try {
            for (index in 0..3) {
                val url = URL(server.base + "latency.txt?x=" + nonce())
                val connection = openConnection(url, "GET", 3000)
                try {
                    val started = System.nanoTime()
                    if (connection.responseCode >= 400) return null
                    connection.inputStream.use { it.readBytes() }
                    if (index > 0) values.add((System.nanoTime() - started) / 1_000_000.0)
                } finally { connection.disconnect() }
            }
            values.sort()
            values[values.size / 2]
        } catch (e: Exception) { null }
    }

    private fun discover(): List<Server> {
        val cached = cache
        if (cached != null && System.currentTimeMillis() - cachedAt < CACHE_MS) return cached
        setMessage("Mencari server Ookla terdekat…")
        val candidates = ArrayList<Server>()
        val url = URL(SERVER_LIST_URL)
        try {
            val connection = openConnection(url, "GET")
            try {
                connection.setRequestProperty("Accept", "application/json, text/plain, */*")
                val code = connection.responseCode
                if (code != 200) {
                    recordHttp("ookla_discovery", 0, null, "GET", url, connection, code)
                    return emptyList()
                }
                val body = connection.inputStream.bufferedReader().use { it.readText() }
                val array = JSONArray(body)
                for (i in 0 until array.length()) {
                    val item = array.optJSONObject(i) ?: continue
                    val host = item.optString("host", "")
                    if (host.isEmpty()) continue
                    candidates.add(Server(host, item.optString("name", ""), item.optString("sponsor", ""), item.opt("id")?.toString() ?: ""))
                    if (candidates.size >= CANDIDATES) break
                }
            } finally { connection.disconnect() }
        } catch (e: Exception) {
            recordException("ookla_discovery", 0, null, url.toString(), e)
            return emptyList()
        }
        val scored = ArrayList<Pair<Double, Server>>()
        for (server in candidates) {
            checkCancel()
            val latency = probeMs(server)
            if (latency != null) scored.add(Pair(latency, server))
        }
        scored.sortBy { it.first }
        val chosen = scored.take(KEEP).map { it.second }
        if (chosen.isEmpty()) {
            errorLog.add("speed_test", "ookla_no_server", "Tidak ada server Ookla yang merespons latency.txt",
                mapOf("candidates" to candidates.map { it.host }), dedupeKey = "ookla_no_server")
        } else {
            cache = chosen
            cachedAt = System.currentTimeMillis()
        }
        return chosen
    }

    // ------------------------------------------------------------------ latensi
    private fun phaseLatency(candidates: List<Server>, t0: Long) {
        setMessage("Mengukur latensi…", "latency")
        val failures = ArrayList<String>()
        for (server in candidates) {
            checkCancel()
            val values = ArrayList<Double>()
            try {
                for (index in 0..LATENCY_SAMPLES) {
                    checkCancel()
                    val url = URL(server.base + "latency.txt?x=" + nonce())
                    val connection = openConnection(url, "GET", 4000)
                    try {
                        val started = System.nanoTime()
                        val code = connection.responseCode
                        if (code >= 400) {
                            failures.add(recordHttp("latency", 0, server, "GET", url, connection, code))
                            values.clear()
                            break
                        }
                        connection.inputStream.use { it.readBytes() }
                        val ms = (System.nanoTime() - started) / 1_000_000.0
                        if (index == 0) continue   // sampel pertama (jabat tangan TLS) dibuang
                        values.add(ms)
                        addSample("latency", (System.nanoTime() - t0) / 1e9, ms, index.toDouble() / LATENCY_SAMPLES)
                        Thread.sleep(120)
                    } finally { connection.disconnect() }
                }
            } catch (c: Cancelled) {
                throw c
            } catch (e: Exception) {
                recordException("latency", 0, server, server.base, e)
                if (values.isEmpty()) failures.add("${server.label} ${e.javaClass.simpleName}")
            }
            if (values.isNotEmpty()) {
                var jitter = 0.0
                for (i in 1 until values.size) jitter += Math.abs(values[i] - values[i - 1])
                if (values.size > 1) jitter /= (values.size - 1)
                val result = JSONObject()
                result.put("avg", Math.round(values.average() * 10) / 10.0).put("min", Math.round(values.min() * 10) / 10.0)
                result.put("max", Math.round(values.max() * 10) / 10.0).put("jitter", Math.round(jitter * 10) / 10.0).put("count", values.size)
                setResult("latency", result, server.label)
                return
            }
        }
        throw PhaseFailure("Gagal mengukur latensi: ${failures.joinToString("; ")}. Detail teknis ikut tersimpan di debug JSON.")
    }

    // ------------------------------------------------------------------ download / upload
    private fun downloadWorker(ctl: Control, candidates: List<Server>, index: Int) {
        try { Thread.sleep(Math.min(index * 100L, 800L)) } catch (e: InterruptedException) { return }
        val buffer = ByteArray(64 * 1024)
        var failures = 0
        while (!ctl.stop.get()) {
            val targetIndex = ctl.targetIndex.get()
            if (targetIndex >= candidates.size) break
            val server = candidates[targetIndex]
            var connection: HttpURLConnection? = null
            var url: URL? = null
            try {
                url = URL(server.base + "random4000x4000.jpg?x=" + nonce())
                connection = openConnection(url, "GET")
                val code = connection.responseCode
                if (code >= 400) {
                    ctl.advance(targetIndex, recordHttp("download", index, server, "GET", url, connection, code))
                    continue
                }
                failures = 0
                val counter = ctl.counterFor(targetIndex)
                connection.inputStream.use { stream ->
                    while (!ctl.stop.get()) {
                        val read = stream.read(buffer)
                        if (read < 0) break
                        ctl.bytes.addAndGet(read.toLong())
                        counter.addAndGet(read.toLong())
                    }
                }
            } catch (e: Exception) {
                if (ctl.stop.get()) break
                failures++
                ctl.errors.add("${e.javaClass.simpleName}: ${e.message}")
                recordException("download", index, server, url?.toString(), e)
                if (failures >= 8) { ctl.advance(targetIndex, "${server.label} ${e.javaClass.simpleName}"); failures = 0 }
                else try { Thread.sleep(400) } catch (ie: InterruptedException) { break }
            } finally {
                try { connection?.disconnect() } catch (e: Exception) { }
            }
        }
    }

    private fun uploadWorker(ctl: Control, candidates: List<Server>, index: Int) {
        try { Thread.sleep(Math.min(index * 100L, 800L)) } catch (e: InterruptedException) { return }
        var failures = 0
        while (!ctl.stop.get()) {
            val targetIndex = ctl.targetIndex.get()
            if (targetIndex >= candidates.size) break
            val server = candidates[targetIndex]
            var connection: HttpURLConnection? = null
            var url: URL? = null
            try {
                url = URL(server.base + "upload.php?x=" + nonce())
                connection = openConnection(url, "POST", 15000)
                connection.doOutput = true
                connection.setFixedLengthStreamingMode(UPLOAD_BYTES)
                connection.setRequestProperty("Content-Type", "application/octet-stream")
                val counter = ctl.counterFor(targetIndex)
                var sent = 0
                connection.outputStream.use { out ->
                    while (sent < UPLOAD_BYTES && !ctl.stop.get()) {
                        val n = Math.min(uploadChunk.size, UPLOAD_BYTES - sent)
                        out.write(uploadChunk, 0, n)   // memblokir sampai data diterima jaringan: laju = kecepatan jalur sebenarnya
                        ctl.bytes.addAndGet(n.toLong())
                        counter.addAndGet(n.toLong())
                        sent += n
                    }
                }
                if (ctl.stop.get()) break
                val code = connection.responseCode
                if (code >= 400) {
                    ctl.advance(targetIndex, recordHttp("upload", index, server, "POST", url, connection, code))
                    continue
                }
                try { connection.inputStream.use { it.readBytes() } } catch (e: Exception) { }
                failures = 0
            } catch (e: Exception) {
                if (ctl.stop.get()) break
                // Server sering menjawab (mis. 403) lalu menutup koneksi sehingga penulisan gagal; utamakan status HTTP-nya.
                val code = try { connection?.responseCode ?: -1 } catch (ignored: Exception) { -1 }
                if (code >= 400 && connection != null && url != null) {
                    ctl.advance(targetIndex, recordHttp("upload", index, server, "POST", url, connection, code))
                    continue
                }
                failures++
                ctl.errors.add("${e.javaClass.simpleName}: ${e.message}")
                recordException("upload", index, server, url?.toString(), e)
                if (failures >= 8) { ctl.advance(targetIndex, "${server.label} ${e.javaClass.simpleName}"); failures = 0 }
                else try { Thread.sleep(400) } catch (ie: InterruptedException) { break }
            } finally {
                try { connection?.disconnect() } catch (e: Exception) { }
            }
        }
    }

    private fun ladderFailure(kind: String, ctl: Control): PhaseFailure {
        val label = if (kind == "download") "download" else "upload"
        return PhaseFailure("Semua server Ookla gagal/menolak pada tahap $label: ${ctl.attempts.joinToString("; ")}. " +
            "Detail teknis ikut tersimpan di debug JSON.")
    }

    private fun phaseStream(kind: String, candidates: List<Server>, t0: Long) {
        setMessage(if (kind == "download") "Download berlangsung…" else "Upload berlangsung…", kind)
        val ctl = Control(candidates.size)
        val threads = ArrayList<Thread>()
        for (i in 0 until CONNECTIONS) {
            val thread = Thread { if (kind == "download") downloadWorker(ctl, candidates, i) else uploadWorker(ctl, candidates, i) }
            thread.isDaemon = true
            thread.start()
            threads.add(thread)
        }
        val phaseStart = System.nanoTime()
        val history = ArrayDeque<DoubleArray>()   // (detik, byte)
        history.addLast(doubleArrayOf(0.0, 0.0))
        val windows = ArrayList<Double>()
        var warmTime = -1.0
        var warmBytes = 0L
        var rel = 0.0
        var total = 0L
        try {
            while (true) {
                Thread.sleep(SAMPLE_MS)
                checkCancel()
                rel = (System.nanoTime() - phaseStart) / 1e9
                total = ctl.bytes.get()
                history.addLast(doubleArrayOf(rel, total.toDouble()))
                while (history.size > 2 && rel - history.first()[0] > WINDOW_SECONDS) history.removeFirst()
                val old = history.first()
                val speed = ((total - old[1]) * 8 / Math.max(rel - old[0], 1e-6)) / 1e6
                if (warmTime < 0 && rel >= WARMUP_SECONDS) { warmTime = rel; warmBytes = total }
                if (warmTime >= 0 && rel - warmTime >= WINDOW_SECONDS - 1e-9) windows.add(speed)
                addSample(kind, (System.nanoTime() - t0) / 1e9, speed, rel / PHASE_SECONDS)
                if (ctl.exhausted()) throw ladderFailure(kind, ctl)
                if (total == 0L && (System.nanoTime() - ctl.changedAt) / 1e9 > NO_DATA_SECONDS) {
                    val index = ctl.targetIndex.get()
                    val reason = "${candidates[index].label} tanpa data (${ctl.errors.firstOrNull() ?: "tidak ada respons dari server"})"
                    if (ctl.hasNext()) ctl.advance(index, reason) else { ctl.attempts.add(reason); throw ladderFailure(kind, ctl) }
                }
                if (rel >= PHASE_SECONDS) break
            }
        } finally {
            ctl.stop.set(true)
            for (thread in threads) { try { thread.join(1000) } catch (e: InterruptedException) { } }
        }
        val average = if (warmTime >= 0 && windows.isNotEmpty() && rel - warmTime > 0)
            (total - warmBytes) * 8 / (rel - warmTime) / 1e6 else total * 8 / Math.max(rel, 1e-6) / 1e6
        val pool: List<Double> = if (windows.isEmpty()) listOf(average) else windows
        var best: Int? = null
        var bestBytes = -1L
        for ((index, counter) in ctl.bytesByTarget) { if (counter.get() > bestBytes) { bestBytes = counter.get(); best = index } }
        val result = JSONObject()
        result.put("avg", Math.round(average * 100) / 100.0).put("max", Math.round(pool.max() * 100) / 100.0)
        result.put("min", Math.round(pool.min() * 100) / 100.0).put("bytes", total).put("seconds", Math.round(rel * 100) / 100.0)
        setResult(kind, result, if (best != null) candidates[best].label else null)
    }
}
