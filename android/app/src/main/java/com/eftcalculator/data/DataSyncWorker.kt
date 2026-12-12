package com.eftcalculator.data

import android.content.Context
import androidx.room.withTransaction
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class DataSyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = try {
        val rows = withContext(Dispatchers.IO) {
            val approved = applicationContext.assets.open("catalog.json").bufferedReader().use {
                CatalogSync.readBundle(it.readText())
            }
            fetchTarkovDev(approved)
        }
        val database = AppDatabase.get(applicationContext)
        database.withTransaction {
            val existing = database.ammoDao().all().associateBy { it.id }
            database.ammoDao().upsertAll(CatalogSync.rowsToSync(rows, existing))
        }
        PreferencesRepository(applicationContext).markSync()
        Result.success()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (_: Exception) {
        // Preserve the last known snapshot. Do not repeatedly fetch a bad response.
        if (runAttemptCount < 2) Result.retry() else Result.failure()
    }

    private fun fetchTarkovDev(approved: List<AmmoEntity>): List<AmmoEntity> {
        val connection = URL("https://json.tarkov.dev/regular/items").openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 15_000
            connection.readTimeout = 25_000
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("User-Agent", "EFT-Calculator-Android/2.2")
            require(connection.responseCode == HttpURLConnection.HTTP_OK)
            require(connection.contentType?.substringBefore(';')?.trim().equals("application/json", true))
            require(connection.contentLengthLong <= CatalogSync.MAX_BYTES)
            val source = CatalogSync.checkedSource(connection.lastModified, approved.first().source)
            return connection.inputStream.use { CatalogSync.parseSnapshot(it, approved) }
                .map { it.copy(source = source) }
        } finally {
            connection.disconnect()
        }
    }

    companion object {
        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<DataSyncWorker>(6, TimeUnit.HOURS)
                .setConstraints(
                    androidx.work.Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build(),
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "eft-data-sync",
                ExistingPeriodicWorkPolicy.KEEP,
                request,
            )
        }
    }
}
