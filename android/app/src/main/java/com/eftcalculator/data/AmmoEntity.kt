package com.eftcalculator.data

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "ammo")
data class AmmoEntity(
    @PrimaryKey val id: String,
    val name: String,
    val shortName: String,
    val caliber: String,
    val damage: Double,
    val penetrationPower: Double,
    val armorDamagePercent: Double,
    val projectileCount: Int,
    val initialSpeed: Double?,
    val source: String,
    val searchText: String,
    val nameZh: String? = null,
)
