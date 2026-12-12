package com.eftcalculator

import com.eftcalculator.data.AmmoEntity
import com.eftcalculator.data.CatalogSync
import java.io.File
import java.io.InputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CatalogSyncTest {
    private val base = AmmoEntity(
        "test-id", "English", "short", "display", 0.0, 0.0, 0.0, 1, 1.0,
        "wiki-reviewed-2026-12-12", "all nicknames", "本地名",
    )
    private val record = """
        {"id":"test-id","name":"localization-key","types":["ammo"],
         "properties":{"propertiesType":"ItemPropertiesAmmo","caliber":"tag",
         "projectileCount":1,"damage":2,"penetrationPower":3,"armorDamage":4,"initialSpeed":5}}
    """.trimIndent()
    private val input = """{"data":{"items":{"unrelated":null,"test-id":$record}}}"""

    private fun decode(json: String, approved: List<AmmoEntity> = listOf(base)) =
        CatalogSync.parseSnapshot(json.byteInputStream(), approved)

    @Test
    fun preservesApprovedNamesAndSearchDataAndIgnoresOtherRows() {
        assertEquals(
            listOf(base.copy(damage = 2.0, penetrationPower = 3.0, armorDamagePercent = 4.0,
                initialSpeed = 5.0, source = "tarkov.dev")),
            decode(input),
        )
    }

    @Test
    fun rejectsPartialMalformedAndAmbiguousResponses() {
        val invalid = listOf(
            input.replace("test-id\":", "another\":"),
            input.replace("\"id\":\"test-id\"", "\"id\":\"different-id\""),
            input.replace("ItemPropertiesAmmo", "other"),
            input.replace("\"ammo\"", "\"not-ammo\""),
            input.replace(":2,", ":1001,"),
            input.replace(":3,", ":201,"),
            input.replace(":1,", ":1.0,"),
            input.replace(":5}", ":3001}"),
            input.replace(":5}", ":5,\"ricochetChance\":-0.01}"),
            input.replace(":1,", ":1.25,"),
            input.replace(":1,", ":65,"),
            input.replace(":2,", ":true,"),
            input.replace(":3,", ":\"3\","),
            input.replace(":4,", ":101,"),
            input.replace(":5}", ":1e999}"),
            input.replace(":5}", ":0}"),
            input.replace("\"unrelated\":null", "\"test-id\":$record"),
            input.replace("\"data\"", "\"errors\":[],\"data\""),
            input + "{}",
            input.dropLast(1),
        )
        invalid.forEach { json ->
            assertTrue("Accepted: $json", runCatching { decode(json) }.isFailure)
        }
        assertTrue(runCatching { decode(input, listOf(base, base.copy(id = "other"))) }.isFailure)
    }

    @Test
    fun ignoresUntrustedContentLengthAndStopsReadingOversizeStreams() {
        val oversized = object : InputStream() {
            override fun read() = ' '.code
            override fun read(b: ByteArray, off: Int, len: Int): Int {
                b.fill(' '.code.toByte(), off, off + len)
                return len
            }
        }
        val failure = runCatching { CatalogSync.parseSnapshot(oversized, listOf(base)) }.exceptionOrNull()
        assertEquals("Snapshot exceeds maximum size", failure?.message)
    }

    @Test
    fun bundleCutoffUsesUtcAndProtectsManualAndNewerRows() {
        fun installs(source: String, synced: Long = 0L) =
            CatalogSync.rowsToInstall(listOf(base), mapOf(base.id to base.copy(source = source)), synced).isNotEmpty()

        val midnight = 1797033600000L // 2026-12-12 00:00 UTC
        assertTrue(installs("tarkov.dev", midnight - 1))
        assertTrue(!installs("tarkov.dev", midnight))
        assertTrue(!installs("manual-override"))
        assertTrue(!installs("user-import"))
        assertTrue(!installs("wiki-reviewed-2027-01-01"))
        assertTrue(installs("wiki-reviewed-2026-10-25"))
        val newer = base.copy(source = "wiki-reviewed-2026-12-13")
        assertEquals(listOf(newer), CatalogSync.rowsToInstall(
            listOf(newer), mapOf(base.id to base.copy(source = "tarkov.dev")), midnight,
        ))
    }

    @Test
    fun missingSpeedKeepsReviewedValue() {
        assertEquals(base.initialSpeed, decode(input.replace(":5}", ":null}")).single().initialSpeed)
    }

    @Test
    fun missingStaleAndFutureHeadersDoNotReachTheDatabase() {
        val midnight = 1797033600000L
        assertEquals("tarkov.dev-2026-12-12", CatalogSync.checkedSource(midnight, base.source, midnight))
        for (bad in listOf(0L, midnight - 1, midnight + 86_400_000L)) {
            assertTrue(runCatching { CatalogSync.checkedSource(bad, base.source, midnight) }.isFailure)
        }
    }

    @Test
    fun refreshDoesNotReplaceManualOrNewerData() {
        val rows = listOf(base.copy(source = "tarkov.dev-2026-12-12"))
        fun syncAgainst(source: String) =
            CatalogSync.rowsToSync(rows, mapOf(base.id to base.copy(source = source)))
        assertTrue(syncAgainst("manual-override").isEmpty())
        assertTrue(syncAgainst("user-import").isEmpty())
        assertTrue(runCatching { syncAgainst("tarkov.dev-2026-12-13") }.isFailure)
        assertEquals(rows, syncAgainst("tarkov.dev-2026-12-11"))
    }

    @Test
    fun bundledCatalogDefinesTheAllowlist() {
        val file = File("../../src/tarkov_armor_sim/resources/items/catalog.json")
        val rows = CatalogSync.readBundle(file.readText())
        assertTrue(rows.size >= 184)
        assertEquals(rows.size, rows.map { it.id }.distinct().size)
        assertEquals(rows, CatalogSync.rowsToInstall(rows, emptyMap(), 0))
    }
}
