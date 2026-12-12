package com.eftcalculator.data

import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.google.gson.Strictness
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.FilterInputStream
import java.io.InputStream
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.TimeZone
import org.json.JSONObject

/** Offline catalog is authoritative for membership, labels, filters and aliases. */
internal object CatalogSync {
    const val MAX_BYTES = 32L * 1024 * 1024

    fun readBundle(raw: String): List<AmmoEntity> {
        val root = JSONObject(raw)
        val version = root.getString("version")
        val items = root.getJSONArray("ammo")
        return (0 until items.length()).map { i ->
            val item = items.getJSONObject(i)
            val name = item.getString("name")
            val short = item.getString("short_name")
            val zh = item.optJSONObject("localized_names")?.optString("zh")
            val caliber = item.getString("caliber")
            val aliases = item.optJSONArray("aliases")?.let { array ->
                (0 until array.length()).joinToString(" ") { array.getString(it) }
            }.orEmpty()
            AmmoEntity(
                item.getString("id"), name, short, caliber, item.getDouble("damage"),
                item.getDouble("penetration_power"), item.getDouble("armor_damage_percent"),
                item.getInt("projectile_count"), item.optDouble("muzzle_velocity").takeIf { it.isFinite() },
                version, "$name $short $caliber ${zh.orEmpty()} $aliases", zh,
            )
        }.also { rows ->
            require(rows.isNotEmpty() && rows.distinctBy { it.id }.size == rows.size)
        }
    }

    private fun reviewTime(source: String): Long? {
        if (!source.matches(Regex("""(?:wiki-reviewed|tarkov\.dev)-\d{4}-\d{2}-\d{2}"""))) return null
        val date = SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).apply {
            timeZone = TimeZone.getTimeZone("UTC")
            isLenient = false
        }
        return runCatching { date.parse(source.takeLast(10))?.time }.getOrNull()
    }

    fun checkedSource(modified: Long, bundled: String, now: Long = System.currentTimeMillis()): String {
        val cutoff = requireNotNull(reviewTime(bundled))
        require(modified >= cutoff && modified / 86_400_000 <= now / 86_400_000) {
            "Missing, stale or future-dated Last-Modified"
        }
        val format = SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).apply {
            timeZone = TimeZone.getTimeZone("UTC")
        }
        return "tarkov.dev-${format.format(java.util.Date(modified))}"
    }

    fun rowsToSync(rows: List<AmmoEntity>, existing: Map<String, AmmoEntity>): List<AmmoEntity> {
        val incoming = requireNotNull(reviewTime(rows.first().source))
        return rows.filter { item ->
            val source = existing[item.id]?.source
            if (source == null || source == "tarkov.dev" || source == "bundled" ||
                source == "TarkovTracker/tarkovdata") return@filter true
            val previous = reviewTime(source) ?: return@filter false // Manual or user-imported.
            require(previous <= incoming) { "Cannot roll back a newer snapshot" }
            true
        }
    }

    fun rowsToInstall(
        bundled: List<AmmoEntity>,
        existing: Map<String, AmmoEntity>,
        lastSync: Long,
    ): List<AmmoEntity> {
        val cutoff = reviewTime(bundled.first().source)
        return bundled.filter { row ->
            when (val source = existing[row.id]?.source) {
                null, "bundled", "TarkovTracker/tarkovdata" -> true
                "tarkov.dev" -> cutoff != null && lastSync < cutoff
                else -> cutoff != null && (reviewTime(source) ?: Long.MAX_VALUE) < cutoff
            }
        }
    }

    // The upstream file contains the entire game catalog, not just our approved subset.
    // Skip unrelated records and enforce a cap even on compressed/chunked responses.
    fun parseSnapshot(stream: InputStream, approved: List<AmmoEntity>): List<AmmoEntity> {
        val allowed = approved.associateBy { it.id }
        require(allowed.isNotEmpty() && allowed.size == approved.size)
        val updates = mutableMapOf<String, AmmoEntity>()
        JsonReader(LimitedStream(stream).reader(Charsets.UTF_8)).use { reader ->
            reader.strictness = Strictness.STRICT
            reader.section("data") {
                reader.section("items") {
                    reader.fields { id ->
                        val item = allowed[id]
                        if (item == null) {
                            reader.skipValue()
                        } else {
                            require(id !in updates)
                            updates[id] = merge(item, JsonParser.parseReader(reader).asJsonObject)
                        }
                    }
                }
            }
            require(reader.peek() == JsonToken.END_DOCUMENT)
        }
        require(updates.size == allowed.size) { "Incomplete snapshot; retaining current data" }
        return approved.map { updates.getValue(it.id) }
    }

    private inline fun JsonReader.section(name: String, consume: () -> Unit) {
        var found = false
        fields { key ->
            require(key != "errors")
            if (key == name) {
                require(!found)
                found = true
                consume()
            } else skipValue()
        }
        require(found) { "Missing $name section" }
    }

    private inline fun JsonReader.fields(consume: (String) -> Unit) {
        beginObject()
        while (hasNext()) consume(nextName())
        endObject()
    }

    private fun JsonObject.number(key: String, range: ClosedFloatingPointRange<Double>): Double {
        val raw = getAsJsonPrimitive(key)
        require(raw.isNumber)
        return raw.asDouble.also { require(it.isFinite() && it in range) }
    }

    private fun merge(item: AmmoEntity, record: JsonObject): AmmoEntity {
        require(record.getAsJsonPrimitive("id").let { it.isString && it.asString == item.id })
        require(record.getAsJsonArray("types").any {
            it.isJsonPrimitive && it.asJsonPrimitive.isString && it.asString == "ammo"
        })
        val props = record.getAsJsonObject("properties")
        require(props.getAsJsonPrimitive("propertiesType").asString == "ItemPropertiesAmmo")
        val count = props.getAsJsonPrimitive("projectileCount")
        require(count.isNumber)
        val integer = requireNotNull(count.asString.toIntOrNull())
        require(integer in 1..64)
        val speed = if (!props.has("initialSpeed") || props["initialSpeed"].isJsonNull) {
            item.initialSpeed
        } else {
            props.number("initialSpeed", Double.MIN_VALUE..3_000.0)
        }
        for (field in listOf("fragmentationChance", "ricochetChance")) {
            if (props.has(field) && !props[field].isJsonNull) props.number(field, 0.0..1.0)
        }
        return item.copy(
            damage = props.number("damage", 0.0..1_000.0),
            penetrationPower = props.number("penetrationPower", 0.0..200.0),
            armorDamagePercent = props.number("armorDamage", 0.0..100.0),
            projectileCount = integer,
            initialSpeed = speed,
            source = "tarkov.dev",
        )
    }

    private class LimitedStream(input: InputStream) : FilterInputStream(input) {
        private var count = 0L

        private fun consume(size: Int) {
            if (size > 0) count += size
            require(count <= MAX_BYTES) { "Snapshot exceeds maximum size" }
        }

        override fun read(): Int = super.read().also { if (it >= 0) consume(1) }

        override fun read(buffer: ByteArray, offset: Int, length: Int): Int =
            super.read(buffer, offset, length).also(::consume)
    }
}
