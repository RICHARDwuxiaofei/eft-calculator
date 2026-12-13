package com.eftcalculator

import android.content.Context
import android.graphics.BitmapFactory
import android.os.Bundle
import android.content.res.Configuration
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Calculate
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Compare
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.HelpOutline
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.material3.adaptive.currentWindowAdaptiveInfo
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.core.view.WindowCompat
import androidx.window.core.layout.WindowSizeClass
import com.eftcalculator.data.AmmoEntity
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToInt

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.getInsetsController(window, window.decorView).isAppearanceLightStatusBars =
            resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK != Configuration.UI_MODE_NIGHT_YES
        setContent { EftCalculatorApp() }
    }
}

private fun text(en: String, zh: String) = if (Locale.getDefault().language.startsWith("zh")) zh else en
private fun number(value: Double) = String.format(Locale.ROOT, "%.1f", value)
private fun percent(value: Double) = number(value * 100) + "%"
private fun AmmoEntity.displayName() = if (Locale.getDefault().language.startsWith("zh")) nameZh ?: name else name
private fun materialName(value: String) = text(value, mapOf("ceramic" to "陶瓷", "steel" to "装甲钢", "aramid" to "芳纶", "uhmwpe" to "超高分子量聚乙烯", "titanium" to "钛", "combined" to "复合材料", "aluminum" to "铝", "glass" to "防弹玻璃")[value] ?: value)
private fun warningText(value: String) = text(value, mapOf(
    "Stomach: no death prediction; black-limb overflow is not modeled." to "腹部不预测致死；尚未模拟黑肢伤害扩散。",
    "Distance decay is a linear sensitivity estimate, NOT verified EFT flight physics." to "距离衰减为线性敏感性估算，尚未经游戏弹道验证。",
    "Distance decay disabled: calculations use muzzle damage/penetration." to "距离衰减已关闭，当前使用枪口处的伤害与穿深。",
    "Backing-soft-armor blunt attenuation is not modeled; blunt damage is approximate." to "尚未模拟后方软甲对钝伤的衰减，钝伤数值为近似值。",
    "All pellets hit this same chosen armor path; no spread or partial-hit selection." to "全部弹丸命中所选护甲路径，未模拟散布或部分命中。"
)[value] ?: value)

private data class CatalogMeta(
    val version: String = "wiki-reviewed",
    val gameVersion: String = "1.3.5.1.48982",
    val reviewedAt: String = "2026-12-13",
    val ammoCount: Int = 0,
    val armorCount: Int = 0,
    val conflictCount: Int = 0,
    val reportPath: String = "docs/AUDIT_2026-12-13.md",
)

private fun loadCatalogMeta(context: Context): CatalogMeta = runCatching {
    val root = JSONObject(context.assets.open("catalog.json").bufferedReader().use { it.readText() })
    val latest = root.optJSONObject("audit")?.optJSONObject("latest_refresh")
    CatalogMeta(
        version = root.optString("version", "wiki-reviewed"),
        gameVersion = latest?.optString("game_version").takeUnless { it.isNullOrBlank() } ?: "1.3.5.1.48982",
        reviewedAt = latest?.optString("reviewed_at").takeUnless { it.isNullOrBlank() } ?: "2026-12-13",
        ammoCount = root.optJSONArray("ammo")?.length() ?: 0,
        armorCount = root.optJSONArray("armor")?.length() ?: 0,
        conflictCount = root.optJSONArray("conflicts")?.length() ?: 0,
        reportPath = latest?.optString("report").takeUnless { it.isNullOrBlank() } ?: "docs/AUDIT_2026-12-13.md",
    )
}.getOrDefault(CatalogMeta())

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EftCalculatorApp(vm: MainViewModel = viewModel()) {
    val state by vm.state.collectAsState()
    val ammo by vm.ammo.collectAsState()
    val favorites by vm.favorites.collectAsState()
    val lastSync by vm.lastSync.collectAsState()
    val query by vm.query.collectAsState()
    var destination by rememberSaveable { mutableIntStateOf(0) }
    var search by rememberSaveable { mutableStateOf(false) }
    var armor by rememberSaveable { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var dataInfo by remember { mutableStateOf(false) }
    var compareCaliber by rememberSaveable { mutableStateOf("") }
    var compareSortByPen by rememberSaveable { mutableStateOf(true) }
    val context = LocalContext.current
    val catalogMeta = remember { loadCatalogMeta(context) }
    val config = LocalConfiguration.current
    val sizeClass = currentWindowAdaptiveInfo().windowSizeClass
    val wide = sizeClass.isWidthAtLeastBreakpoint(WindowSizeClass.WIDTH_DP_MEDIUM_LOWER_BOUND) ||
        (config.orientation == Configuration.ORIENTATION_LANDSCAPE && config.screenWidthDp >= 560)
    val compactHeight = config.screenHeightDp < 480
    val navItems = listOf(
        Triple(R.string.nav_quick, Icons.Default.Calculate, 0),
        Triple(R.string.nav_compare, Icons.Default.Compare, 1),
        Triple(R.string.nav_favorites, Icons.Default.Favorite, 2),
    )
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme(primary = Color(0xFFEBC26A), surface = Color(0xFF131820), background = Color(0xFF0D1116)) else lightColorScheme(primary = Color(0xFF775A18))) {
        Scaffold(topBar = {
            TopAppBar(
                expandedHeight = if (compactHeight) 48.dp else TopAppBarDefaults.TopAppBarExpandedHeight,
                title = { Text("EFT Calculator", fontWeight = FontWeight.Bold, fontSize = if (compactHeight) 18.sp else 22.sp) },
                actions = {
                    IconButton(onClick = { search = true }) { Icon(Icons.Default.Search, stringResource(R.string.search)) }
                    IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, stringResource(R.string.menu)) }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text(stringResource(R.string.sync_data)) }, onClick = { vm.syncNow(); menu = false; dataInfo = true })
                        DropdownMenuItem(text = { Text(stringResource(R.string.settings_data)) }, onClick = { dataInfo = true; menu = false })
                    }
                },
            )
        }, bottomBar = {
            if (!wide) {
                NavigationBar {
                    navItems.forEach { (label, icon, index) ->
                        NavigationBarItem(selected = destination == index, onClick = { destination = index },
                            icon = { Icon(icon, stringResource(label)) }, label = { Text(stringResource(label)) })
                    }
                }
            }
        }) { padding ->
            val content: @Composable (Modifier) -> Unit = { contentModifier ->
                if (destination == 0) {
                    if (wide) Row(
                        contentModifier.padding(horizontal = if (compactHeight) 8.dp else 12.dp, vertical = if (compactHeight) 4.dp else 8.dp),
                        horizontalArrangement = Arrangement.spacedBy(if (compactHeight) 8.dp else 12.dp),
                    ) {
                        Column(Modifier.weight(if (compactHeight) 0.49f else 0.45f).fillMaxHeight().verticalScroll(rememberScrollState())) {
                            Inputs(state, vm, { search = true }, { armor = true }, compact = compactHeight)
                        }
                        Column(Modifier.weight(if (compactHeight) 0.51f else 0.55f).fillMaxHeight().verticalScroll(rememberScrollState())) {
                            Results(state, vm::simulate, compact = compactHeight)
                        }
                    } else LazyColumn(contentModifier.padding(horizontal = 12.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        item {
                            OutlinedCard(Modifier.fillMaxWidth()) {
                                Row(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                                    Column(Modifier.weight(1f)) {
                                        Text(text("First-shot penetration", "首发穿透率"), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Text(state.result?.let { percent(it.penetration) } ?: "—",
                                            style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                                    }
                                    Column(horizontalAlignment = Alignment.End) {
                                        Text(text("1st dmg / 3-shot pen", "首发伤 / 前3发穿透"), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Text(state.result?.let { "${number(it.healthDamage + it.bluntDamage)} · ${percent(it.threeShot)}" } ?: "—",
                                            style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                    }
                                }
                            }
                        }
                        item { Inputs(state, vm, { search = true }, { armor = true }) }
                        item { Results(state, vm::simulate) }
                    }
                } else {
                    val baseList = if (destination == 1) ammo else favorites
                    val calibers = remember(ammo) { ammo.map { displayCaliber(it.caliber) }.distinct().sorted() }
                    val filtered = remember(baseList, destination, compareCaliber, compareSortByPen) {
                        val byCaliber = if (destination == 1 && compareCaliber.isNotEmpty()) {
                            baseList.filter { caliberMatches(it.caliber, compareCaliber) }
                        } else baseList
                        if (destination == 1) {
                            if (compareSortByPen) byCaliber.sortedWith(compareByDescending<AmmoEntity> { it.penetrationPower }.thenByDescending { it.damage })
                            else byCaliber.sortedWith(compareByDescending<AmmoEntity> { it.damage * it.projectileCount }.thenByDescending { it.penetrationPower })
                        } else byCaliber
                    }
                    LazyColumn(contentModifier.padding(horizontal = 12.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        item {
                            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(
                                    if (destination == 1) text("Ammo data comparison (not penetration probabilities)", "弹药数据对比（非穿透概率）")
                                    else stringResource(R.string.nav_favorites),
                                    style = MaterialTheme.typography.titleSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                                if (destination == 1) {
                                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.horizontalScroll(rememberScrollState())) {
                                        FilterChip(selected = compareSortByPen, onClick = { compareSortByPen = true }, label = { Text(text("Sort: Pen", "穿深降序")) })
                                        FilterChip(selected = !compareSortByPen, onClick = { compareSortByPen = false }, label = { Text(text("Sort: Damage", "伤害降序")) })
                                        FilterChip(selected = compareCaliber.isEmpty(), onClick = { compareCaliber = "" }, label = { Text(text("All", "全部")) })
                                        calibers.take(10).forEach { cal ->
                                            FilterChip(selected = compareCaliber == cal, onClick = { compareCaliber = if (compareCaliber == cal) "" else cal }, label = { Text(cal) })
                                        }
                                    }
                                }
                            }
                        }
                        items(filtered, key = { it.id }) { item ->
                            AmmoRow(item, highlighted = item.id == state.selectedAmmo?.id) { vm.selectAmmo(item); destination = 0 }
                        }
                    }
                }
            }
            if (wide) {
                Row(Modifier.padding(padding).fillMaxSize()) {
                    NavigationRail(modifier = Modifier.fillMaxHeight().width(if (compactHeight) 68.dp else 80.dp)) {
                        navItems.forEach { (label, icon, index) ->
                            NavigationRailItem(
                                selected = destination == index,
                                onClick = { destination = index },
                                icon = { Icon(icon, stringResource(label)) },
                                label = { Text(stringResource(label), fontSize = if (compactHeight) 11.sp else 12.sp, maxLines = 1) },
                            )
                        }
                    }
                    VerticalDivider()
                    content(Modifier.weight(1f).fillMaxHeight())
                }
            } else {
                content(Modifier.padding(padding).fillMaxSize())
            }
        }
        if (search) AmmoPicker(ammo, query, { vm.query.value = it }, { vm.selectAmmo(it); search = false }, { search = false })
        if (armor) ArmorEditor(state.armor, vm, { armor = false })
        if (dataInfo) {
            val syncText = if (lastSync > 0L) SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.getDefault()).format(Date(lastSync))
            else text("Bundled catalog only", "仅使用内置核验目录")
            AlertDialog(
                onDismissRequest = { dataInfo = false },
                confirmButton = { TextButton(onClick = { dataInfo = false }) { Text(text("Close", "关闭")) } },
                title = { Text(stringResource(R.string.settings_data)) },
                text = {
                    Text(
                        text(
                            "PvP regular catalog ${catalogMeta.version} (EFT ${catalogMeta.gameVersion}), reviewed ${catalogMeta.reviewedAt}. " +
                                "${catalogMeta.ammoCount} ammo & ${catalogMeta.armorCount} plates with exact item-ID icons. " +
                                "${catalogMeta.conflictCount} documented source notes/conflicts retained without guessing. " +
                                "Last online sync: $syncText. Online refresh retains the last valid database on failure. " +
                                "Ballistics uses a community approximation. See ${catalogMeta.reportPath}.",
                            "PvP 正式版目录 ${catalogMeta.version}（游戏版本 ${catalogMeta.gameVersion}），核验日期：${catalogMeta.reviewedAt}。" +
                                "共 ${catalogMeta.ammoCount} 种弹药与 ${catalogMeta.armorCount} 块插板，图片按物品 ID 绑定。" +
                                "已记录 ${catalogMeta.conflictCount} 项来源差异/冲突，未猜测覆盖。最近在线同步：$syncText。" +
                                "联网刷新失败时保留上次可用版本。护甲模型为社区近似，详见 ${catalogMeta.reportPath}。",
                        ),
                    )
                },
            )
        }
    }
}

@Composable
private fun Inputs(state: CalculatorState, vm: MainViewModel, onSearch: () -> Unit, onArmor: () -> Unit, compact: Boolean = false) {
    var advanced by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val armorCatalog = remember { loadArmor(context) }
    val cardPad = if (compact) 8.dp else 12.dp
    val gap = if (compact) 6.dp else 10.dp
    val iconSize = if (compact) 34.dp else 46.dp
    OutlinedCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(cardPad), verticalArrangement = Arrangement.spacedBy(gap)) {
            Text(stringResource(R.string.query_parameters), style = if (compact) MaterialTheme.typography.titleSmall else MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            Surface(
                shape = MaterialTheme.shapes.medium,
                tonalElevation = 1.dp,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier.fillMaxWidth().clickable(onClick = onSearch),
            ) {
                Row(
                    Modifier.padding(horizontal = if (compact) 8.dp else 10.dp, vertical = if (compact) 6.dp else 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(if (compact) 8.dp else 10.dp),
                ) {
                    val item = state.selectedAmmo
                    if (item != null) {
                        ItemIcon(item.id.removePrefix("custom-"), "ammo", item.name, size = iconSize)
                        Column(Modifier.weight(1f)) {
                            Text(
                                "${item.shortName} · ${displayCaliber(item.caliber)}",
                                fontWeight = FontWeight.Bold,
                                fontSize = if (compact) 13.sp else 15.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text("DMG ${number(item.damage)} · PEN ${number(item.penetrationPower)} · AD ${number(item.armorDamagePercent)}%", "伤 ${number(item.damage)} · 穿 ${number(item.penetrationPower)} · 甲伤 ${number(item.armorDamagePercent)}%"),
                                fontSize = if (compact) 10.5.sp else 12.sp,
                                lineHeight = if (compact) 14.sp else 16.sp,
                                color = MaterialTheme.colorScheme.primary,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            if (item.projectileCount > 1) {
                                Text(text("${item.projectileCount} pellets (all hit path)", "×${item.projectileCount} 弹丸（全命中同一路径）"), fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    } else {
                        Text(stringResource(R.string.choose_ammo), modifier = Modifier.weight(1f))
                    }
                    Icon(Icons.Default.ChevronRight, contentDescription = null, tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(if (compact) 18.dp else 24.dp))
                }
            }
            Surface(
                shape = MaterialTheme.shapes.medium,
                tonalElevation = 1.dp,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier.fillMaxWidth().clickable(onClick = onArmor),
            ) {
                Column(Modifier.padding(horizontal = if (compact) 8.dp else 10.dp, vertical = if (compact) 6.dp else 10.dp), verticalArrangement = Arrangement.spacedBy(if (compact) 4.dp else 6.dp)) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(stringResource(R.string.armor_layers) + " (${state.armor.size})", fontWeight = FontWeight.SemiBold, fontSize = if (compact) 12.sp else 13.sp)
                        Icon(Icons.Default.ChevronRight, contentDescription = null, tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(if (compact) 18.dp else 24.dp))
                    }
                    state.armor.forEachIndexed { i, layer ->
                        val known = armorCatalog.firstOrNull { it.id == layer.itemId }
                        val label = if (known != null && layer.name in listOf(known.nameEn, known.nameZh, "SAPI level III+ ballistic plate")) text(known.nameEn, known.nameZh) else layer.name
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            ItemIcon(layer.itemId, "armor", layer.name, size = iconSize)
                            Column(Modifier.weight(1f)) {
                                Text("${i + 1}. ${if (layer.enabled) "" else text("[Disabled] ", "[已停用] ")}$label", fontWeight = FontWeight.Medium, fontSize = if (compact) 12.sp else 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(text("C${layer.armorClass}", "${layer.armorClass}级") + " · ${materialName(layer.material)} · ${number(layer.durability.toDouble())}/${number(layer.repairedMaximum.toDouble())}", fontSize = if (compact) 10.5.sp else 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                Text(stringResource(R.string.burst_value, state.shots), fontSize = if (compact) 12.sp else 13.sp)
                Text("${state.shots}", fontWeight = FontWeight.Bold, fontSize = if (compact) 13.sp else 14.sp, color = MaterialTheme.colorScheme.primary)
            }
            Slider(
                value = state.shots.toFloat(),
                onValueChange = { vm.updateConditions(shots = it.roundToInt().coerceIn(1, 20)) },
                valueRange = 1f..20f,
                steps = 18,
                modifier = if (compact) Modifier.height(28.dp) else Modifier,
            )
            TextButton(onClick = { advanced = !advanced }, contentPadding = PaddingValues(horizontal = 4.dp, vertical = 0.dp)) {
                Text(if (advanced) text("Hide advanced settings", "收起专业参数") else text("Body part, distance and reset settings", "命中部位、距离与重置设置"), fontSize = if (compact) 12.sp else 14.sp)
            }
            if (advanced) {
            TextButton(onClick = vm::toggleFavorite, enabled = state.selectedAmmo != null) { Text(stringResource(R.string.toggle_favorite)) }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                TextButton(onClick = vm::resetAmmo) { Text(stringResource(R.string.reset_ammo)) }
                TextButton(onClick = vm::resetArmor) { Text(stringResource(R.string.reset_armor)) }
                TextButton(onClick = vm::resetAll) { Text(stringResource(R.string.reset_all)) }
            }
            Selector(text("Body part", "\u547d\u4e2d\u90e8\u4f4d"), state.bodyPart,
                listOf("thorax" to text("Thorax (85 HP)", "\u80f8\u90e8 (85 HP)"), "head" to text("Head (35 HP)", "\u5934\u90e8 (35 HP)"), "stomach" to text("Stomach (no kill prediction)", "\u8179\u90e8\uff08\u4e0d\u9884\u6d4b\u81f4\u6b7b\uff09"))) { vm.updatePhysics(bodyPart = it) }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = state.distanceDecay, onCheckedChange = { vm.updatePhysics(distanceDecay = it) })
                Text(text("Experimental distance decay (unverified)", "\u5b9e\u9a8c\u6027\u8ddd\u79bb\u8870\u51cf\uff08\u672a\u5b9e\u6d4b\uff09"))
            }
            Text(stringResource(R.string.distance_value, state.distance))
            Slider(value = state.distance.toFloat(), onValueChange = { vm.updateConditions(distance = it.roundToInt()) }, valueRange = 0f..1000f, enabled = state.distanceDecay)
            }
        }
    }
}

@Composable
private fun MetricTile(label: String, value: String, modifier: Modifier = Modifier, compact: Boolean = false) {
    Surface(
        modifier = modifier,
        shape = MaterialTheme.shapes.small,
        tonalElevation = 1.dp,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(Modifier.padding(horizontal = if (compact) 8.dp else 10.dp, vertical = if (compact) 5.dp else 8.dp)) {
            Text(label, fontSize = if (compact) 10.sp else 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(value, fontSize = if (compact) 15.sp else 18.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun Results(state: CalculatorState, onSimulate: () -> Unit, compact: Boolean = false) {
    val r = state.result
    var details by rememberSaveable { mutableStateOf(false) }
    val cardPad = if (compact) 8.dp else 12.dp
    val gap = if (compact) 6.dp else 10.dp
    OutlinedCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(cardPad), verticalArrangement = Arrangement.spacedBy(gap)) {
            Text(stringResource(R.string.first_shot_all_armor), fontSize = if (compact) 11.sp else 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(
                r?.let { percent(it.penetration) } ?: "\u2014",
                fontSize = if (compact) 32.sp else 44.sp,
                lineHeight = if (compact) 36.sp else 48.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
            )
            if (state.calculating) LinearProgressIndicator(Modifier.fillMaxWidth())
            state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            if (r == null) Text(if (state.calculating) stringResource(R.string.calculating) else stringResource(R.string.choose_ammo_auto))
            else {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(if (compact) 6.dp else 8.dp)) {
                    MetricTile(text("First ${minOf(3, state.shots)}-shot pen", "前 ${minOf(3, state.shots)} 发穿透"), percent(r.threeShot), Modifier.weight(1f), compact)
                    MetricTile(text("Burst expected dmg", "整轮期望伤"), number(r.burstDamage), Modifier.weight(1f), compact)
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(if (compact) 6.dp else 8.dp)) {
                    MetricTile(text("1st flesh / blunt", "首发肉伤 / 钝伤"), "${number(r.healthDamage)} / ${number(r.bluntDamage)}", Modifier.weight(1f), compact)
                    MetricTile(text("On-pen flesh dmg", "击穿时肉伤"), r.conditionalDamage?.let(::number) ?: "—", Modifier.weight(1f), compact)
                }
                Text(
                    if (r.samples == 0) text("Exact single-projectile expectation", "单弹丸解析期望")
                    else text("${r.samples} samples · 95% CI ${percent(r.intervalLow)} - ${percent(r.intervalHigh)}", "抽样 ${r.samples} 次 · 95% 区间 ${percent(r.intervalLow)} - ${percent(r.intervalHigh)}"),
                    fontSize = if (compact) 10.sp else 11.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                TextButton(onClick = { details = !details }, contentPadding = PaddingValues(horizontal = 4.dp, vertical = 0.dp)) {
                    Text(if (details) text("Hide detailed charts and layers", "收起图表与分层详情") else text("Show charts and layer details", "展开图表与分层详情"), fontSize = if (compact) 12.sp else 14.sp)
                }
                if (details) {
                Text(text("Community model uncertainty is NOT included in the sampling interval.", "抽样区间不包含游戏模型的不确定性。"), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text("${r.rulesetVersion} · ${r.dataVersion}", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(text("Per-trigger penetration (%)", "\u9010\u53d1\u7a7f\u900f\u6982\u7387 (%)"))
                LineChart(listOf(r.burst.map { it.penetrationPercent }), 100.0, 1)
                if (r.durability.firstOrNull()?.isNotEmpty() == true) {
                    Text(text("Armor durability (points); x=0 is before firing", "\u62a4\u7532\u8010\u4e45\uff08\u70b9\uff09\uff1b0 \u4e3a\u5c04\u51fb\u524d"))
                    val series = r.durability[0].indices.map { i -> r.durability.map { it[i] } }
                    LineChart(series, series.flatten().maxOrNull()?.coerceAtLeast(1.0) ?: 1.0, 0)
                    state.armor.filter { it.enabled }.forEachIndexed { i, a -> Text("${i + 1}. ${a.name}", fontSize = 11.sp) }
                }
                Text(text("Layer table: FIRST projectile only", "\u5206\u5c42\u8be6\u60c5\uff1a\u4ec5\u9996\u9897\u5f39\u4e38"), fontWeight = FontWeight.Bold)
                r.layers.forEach { Text("${it.name}: ${number(it.penetrationPercent)}% | ${number(it.durabilityAfter)}", fontSize = 12.sp) }
                Text(text("Trigger | penetration | cumulative kill probability", "\u53d1\u6570 | \u7a7f\u900f | \u7d2f\u8ba1\u81f4\u6b7b\u6982\u7387"), fontWeight = FontWeight.Bold)
                r.burst.forEach { Text("${it.shot} | ${number(it.penetrationPercent)}% | ${it.killPercent?.let { v -> number(v) + "%" } ?: text("Not modeled", "未建模")}", fontSize = 12.sp) }
                r.warnings.forEach { Text(warningText(it), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                }
            }
            OutlinedButton(onClick = onSimulate, enabled = !state.calculating && state.selectedAmmo != null) { Text(stringResource(R.string.run_monte_carlo)) }
        }
    }
}

@Composable
private fun LineChart(series: List<List<Double>>, maxY: Double, firstX: Int) {
    val colors = listOf(MaterialTheme.colorScheme.primary, Color(0xFF82C690), Color(0xFF7AAEDD), Color(0xFFDB91C6))
    Column {
        Text("0 - ${number(maxY)}", fontSize = 11.sp)
        Canvas(Modifier.fillMaxWidth().height(130.dp)) {
            drawLine(Color.Gray, Offset(0f, size.height), Offset(size.width, size.height), 1f)
            drawLine(Color.Gray, Offset.Zero, Offset(0f, size.height), 1f)
            series.forEachIndexed { n, values ->
                val points = values.mapIndexed { i, value -> Offset(size.width * i / maxOf(1, values.size - 1), size.height * (1 - value.coerceIn(0.0, maxY) / maxY).toFloat()) }
                points.zipWithNext().forEach { (a, b) -> drawLine(colors[n % colors.size], a, b, 3f) }
                points.forEach { drawCircle(colors[n % colors.size], 3f, it) }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) { Text(firstX.toString(), fontSize = 11.sp); Text(((series.firstOrNull()?.size ?: 1) - 1 + firstX).toString(), fontSize = 11.sp) }
    }
}

@Composable
private fun ItemIcon(id: String, kind: String, description: String, size: Dp = 46.dp) {
    val context = LocalContext.current
    val bitmap = remember(id, kind) { runCatching { context.assets.open("$kind-live/$id.webp").use(BitmapFactory::decodeStream) }.getOrNull() }
    if (bitmap != null) Image(bitmap.asImageBitmap(), description, Modifier.size(size))
    else Icon(Icons.Default.HelpOutline, text("No verified item image", "\u65e0\u5df2\u6838\u5bf9\u56fe\u6807"), Modifier.size((size.value - 6f).coerceAtLeast(24f).dp))
}

@Composable
private fun AmmoRow(item: AmmoEntity, highlighted: Boolean = false, onSelect: () -> Unit) {
    Surface(
        shape = MaterialTheme.shapes.medium,
        tonalElevation = if (highlighted) 3.dp else 1.dp,
        border = BorderStroke(1.dp, if (highlighted) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier.fillMaxWidth().clickable(onClick = onSelect),
    ) {
        Row(Modifier.padding(horizontal = 10.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            ItemIcon(item.id, "ammo", item.name)
            Column(Modifier.weight(1f)) {
                Text(item.displayName(), fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("${displayCaliber(item.caliber)} · " + text("AD", "甲伤") + " ${number(item.armorDamagePercent)}%" + if (item.projectileCount > 1) " · ×${item.projectileCount}" else "", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(text("PEN", "穿") + " ${number(item.penetrationPower)}", fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary, fontSize = 13.sp)
                Text(text("DMG", "伤") + " ${number(item.damage)}", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AmmoPicker(ammo: List<AmmoEntity>, query: String, onQuery: (String) -> Unit, onSelect: (AmmoEntity) -> Unit, onDismiss: () -> Unit) {
    var caliber by remember { mutableStateOf("") }
    var sortByPen by remember { mutableStateOf(false) }
    val calibers = remember(ammo) { ammo.map { displayCaliber(it.caliber) }.distinct().sorted() }
    val shown = remember(ammo, caliber, sortByPen) {
        val list = ammo.filter { caliberMatches(it.caliber, caliber) }
        if (sortByPen) list.sortedWith(compareByDescending<AmmoEntity> { it.penetrationPower }.thenByDescending { it.damage }) else list
    }
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().fillMaxHeight(0.92f).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.choose_ammo), style = MaterialTheme.typography.titleLarge)
            OutlinedTextField(value = query, onValueChange = onQuery, label = { Text(stringResource(R.string.search)) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.horizontalScroll(rememberScrollState())) {
                FilterChip(selected = sortByPen, onClick = { sortByPen = !sortByPen }, label = { Text(text("Sort: Pen", "穿深降序")) })
                FilterChip(selected = caliber.isEmpty(), onClick = { caliber = "" }, label = { Text(text("All", "全部")) })
                calibers.take(10).forEach { cal ->
                    FilterChip(selected = caliber == cal, onClick = { caliber = if (caliber == cal) "" else cal }, label = { Text(cal) })
                }
            }
            Selector(text("Caliber", "\u53e3\u5f84"), caliber, listOf("" to text("All calibers", "\u5168\u90e8\u53e3\u5f84")) + calibers.map { it to it }) { caliber = it }
            LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items(shown, key = { it.id }) { AmmoRow(it) { onSelect(it) } }
            }
        }
    }
}

private fun loadArmor(context: Context): List<ArmorPlatePreset> = runCatching {
    val root = JSONObject(context.assets.open("catalog.json").bufferedReader().use { it.readText() })
    val array = root.getJSONArray("armor")
    (0 until array.length()).map { i ->
        val o = array.getJSONObject(i)
        val zones = o.getJSONArray("slots")
        ArmorPlatePreset(
            o.getString("id"),
            o.getString("name"),
            o.getString("name_zh"),
            o.getInt("armor_class"),
            o.getDouble("durability").toFloat(),
            o.getString("material"),
            (0 until zones.length()).map { zones.getString(it) }.toSet(),
            o.optDouble("blunt_throughput", 0.1).takeIf { it.isFinite() } ?: 0.1,
            o.optString("layer_type", "plate").ifBlank { "plate" },
        )
    }
}.getOrElse { armorPlatePresets }

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ArmorEditor(layers: List<ArmorInput>, vm: MainViewModel, onDismiss: () -> Unit) {
    var index by remember { mutableIntStateOf(0) }
    val selected = index.coerceIn(0, maxOf(0, layers.lastIndex))
    val current = layers.getOrNull(selected) ?: ArmorInput()
    val context = LocalContext.current
    val catalog = remember { loadArmor(context) }
    var armorClass by remember(current) { mutableIntStateOf(current.armorClass) }
    var material by remember(current) { mutableStateOf(current.material) }
    var layerType by remember(current) { mutableStateOf(current.layerType) }
    var enabled by remember(current) { mutableStateOf(current.enabled) }
    var name by remember(current) { mutableStateOf(current.name) }
    var original by remember(current) { mutableStateOf(number(current.maximum.toDouble())) }
    var repaired by remember(current) { mutableStateOf(number(current.repairedMaximum.toDouble())) }
    var durability by remember(current) { mutableStateOf(number(current.durability.toDouble())) }
    var throughput by remember(current) { mutableStateOf(number(current.bluntThroughput * 100)) }
    var presetId by remember(current) { mutableStateOf(current.itemId) }
    var filterClass by remember { mutableStateOf("") }
    var filterMaterial by remember { mutableStateOf("") }
    val materials = listOf("aramid", "uhmwpe", "combined", "titanium", "aluminum", "steel", "ceramic", "glass")
    val o = original.toFloatOrNull()?.takeIf { it.isFinite() && it > 0f && it <= 10000f }
    val r = repaired.toFloatOrNull()?.takeIf { it.isFinite() && it > 0f && o != null && it <= o }
    val d = durability.toFloatOrNull()?.takeIf { it.isFinite() && it >= 0f && r != null && it <= r }
    val b = throughput.toDoubleOrNull()?.takeIf { it.isFinite() && it in 0.0..100.0 }
    val valid = o != null && r != null && d != null && b != null && name.isNotBlank()
    fun value() = ArmorInput(armorClass = armorClass, material = material, durability = d!!, maximum = o!!,
        repairedMaximum = r!!, name = name, layerType = layerType, bluntThroughput = b!! / 100, enabled = enabled, itemId = presetId)
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().fillMaxHeight(0.94f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(stringResource(R.string.armor_layers), style = MaterialTheme.typography.titleLarge)
            Text(text("Order is outside to body. Separate front/back plates are NOT stacked automatically.", "\u7531\u5916\u5411\u5185\u6392\u5217\u3002\u524d\u540e\u63d2\u677f\u4e0d\u4f1a\u81ea\u52a8\u53e0\u52a0\u4e3a\u540c\u4e00\u547d\u4e2d\u8def\u5f84\u3002"))
            if (layers.isNotEmpty()) Selector(text("Edit layer", "\u7f16\u8f91\u5f53\u524d\u5c42"), selected.toString(), layers.mapIndexed { i, a -> i.toString() to "${i + 1}. ${a.name}" }) { index = it.toInt() }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TextButton(onClick = { vm.moveArmor(selected, -1); index = (selected - 1).coerceAtLeast(0) }, enabled = selected > 0) { Text(text("Outward", "\u4e0a\u79fb")) }
                TextButton(onClick = { vm.moveArmor(selected, 1); index = (selected + 1).coerceAtMost(layers.lastIndex) }, enabled = selected < layers.lastIndex) { Text(text("Inward", "\u4e0b\u79fb")) }
                TextButton(onClick = { vm.removeArmor(selected); index = 0 }, enabled = layers.isNotEmpty()) { Text(text("Remove", "\u5220\u9664")) }
            }
            Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(enabled, { enabled = it }); Text(text("Layer enabled", "\u542f\u7528\u6b64\u5c42")) }
            Selector(text("Preset class filter", "\u9884\u8bbe\u7b5b\u9009\uff1a\u7b49\u7ea7"), filterClass, listOf("" to text("All", "全部")) + (1..6).map { it.toString() to it.toString() }) { filterClass = it }
            Selector(text("Preset material filter", "\u9884\u8bbe\u7b5b\u9009\uff1a\u6750\u8d28"), filterMaterial, listOf("" to text("All", "全部")) + materials.map { it to materialName(it) }) { filterMaterial = it }
            val options = catalog.filter { (filterClass.isEmpty() || it.armorClass.toString() == filterClass) && (filterMaterial.isEmpty() || it.material == filterMaterial) }
            Selector(text("Verified plate presets", "\u5df2\u6838\u5bf9\u63d2\u677f\u9884\u8bbe"), presetId, listOf("" to text("Custom / select", "\u81ea\u5b9a\u4e49 / \u9009\u62e9")) + options.map { it.id to "${text(it.nameEn, it.nameZh)} | ${it.armorClass} | ${materialName(it.material)} | ${it.durability}" }) { id ->
                presetId = id
                catalog.firstOrNull { it.id == id }?.let { p ->
                    armorClass = p.armorClass; material = p.material; name = text(p.nameEn, p.nameZh)
                    original = number(p.durability.toDouble()); repaired = original; durability = original
                    layerType = p.layerType; throughput = number(p.bluntThroughput * 100)
                }
            }
            if (presetId.isNotEmpty()) ItemIcon(presetId, "armor", name)
            TextField(name, { name = it }, label = { Text(stringResource(R.string.layer_name)) }, modifier = Modifier.fillMaxWidth())
            Selector(text("Layer type", "\u9632\u62a4\u5c42\u7c7b\u578b"), layerType, listOf("plate" to text("Plate", "插板"), "soft" to text("Soft armor", "软甲"), "helmet" to text("Helmet (no ricochet)", "头盔（不模拟跳弹）"))) { layerType = it; presetId = "" }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(5.dp)) { (1..6).forEach { n -> FilterChip(selected = armorClass == n, onClick = { armorClass = n; presetId = ""; name = text("Custom armor", "\u81ea\u5b9a\u4e49\u62a4\u7532") }, label = { Text(n.toString()) }) } }
            Selector(text("Material", "\u6750\u8d28"), material, materials.map { it to materialName(it) }) { material = it; presetId = ""; name = text("Custom armor", "\u81ea\u5b9a\u4e49\u62a4\u7532") }
            TextField(original, { original = it }, label = { Text(stringResource(R.string.original_durability)) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            TextField(repaired, { repaired = it }, label = { Text(text("Repaired maximum", "\u4fee\u540e\u8010\u4e45\u4e0a\u9650")) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            TextField(durability, { durability = it }, label = { Text(stringResource(R.string.current_durability)) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            if (r != null && r > 0 && d != null) Slider(d, { durability = number(it.toDouble()) }, valueRange = 0f..r)
            if (d != null && o != null) Text(text("Effective durability uses current / original", "\u6709\u6548\u8010\u4e45\u6bd4\u4f8b = \u5f53\u524d / \u539f\u5382") + ": ${percent((d / o).toDouble())}")
            TextField(throughput, { throughput = it }, label = { Text(text("Blunt throughput (%) - item-specific", "\u949d\u4f24\u4f20\u9012 (%) - \u6309\u7269\u54c1\u586b\u5199")) }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            if (!valid) Text(text("Required: 0 <= current <= repaired <= original; throughput 0-100%.", "\u9700\u8981\uff1a0 <= \u5f53\u524d <= \u4fee\u540e <= \u539f\u5382\uff1b\u949d\u4f24 0-100%\u3002"), color = MaterialTheme.colorScheme.error)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { vm.updateArmor(selected, value()); onDismiss() }, enabled = valid && layers.isNotEmpty()) { Text(stringResource(R.string.update_current_layer)) }
                Button(onClick = { vm.addArmor(value()); onDismiss() }, enabled = valid && layers.size < 12) { Text(stringResource(R.string.append_next_layer)) }
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun Selector(label: String, value: String, options: List<Pair<String, String>>, onSelect: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box(Modifier.fillMaxWidth()) {
        OutlinedButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) { Text("$label: ${options.firstOrNull { it.first == value }?.second ?: value}") }
        DropdownMenu(open, { open = false }, modifier = Modifier.heightIn(max = 360.dp)) {
            options.forEach { (id, title) -> DropdownMenuItem(text = { Text(title) }, onClick = { open = false; onSelect(id) }) }
        }
    }
}
