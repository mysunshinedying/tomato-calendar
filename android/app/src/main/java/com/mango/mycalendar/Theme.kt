package com.mango.mycalendar

import org.json.JSONObject
import kotlin.math.pow
import kotlin.math.roundToInt

/** 색상 테마. PC 앱의 mycal/theme.py와 같은 계산을 한다. 하나를 고치면 다른 쪽도 같이 고쳐야 한다. */
object Theme {
    // 이름, 버튼(accent), 선(primary), 주말·연한 버튼(secondary)
    private val BASE = linkedMapOf(
        "lavender" to listOf("라벤더", "#dccae7", "#e6d7f0", "#f0e6f5"),
        "pink" to listOf("분홍", "#feb6c1", "#fec0cb", "#ffe4e1"),
        "blue" to listOf("하늘", "#b6d8fd", "#c0dafd", "#e1edfe"),
        "mint" to listOf("민트", "#b9e6d4", "#c9edda", "#e1f5ed"),
        "peach" to listOf("살구", "#f7c4a5", "#f9d3bc", "#fdeee4"),
        "lemon" to listOf("레몬", "#f3dc8c", "#f6e6a9", "#fcf5d8"),
        "beige" to listOf("베이지", "#e2d3be", "#eadfcf", "#f5eee4"),
        "gray" to listOf("회색", "#c9c5cd", "#dad7de", "#eeedf0"),
    )
    // 주말 칸, 연한 버튼, 선
    private val DARK = mapOf(
        "lavender" to listOf("#a08ec1", "#54496a", "#6a5c82"),
        "pink" to listOf("#c98a97", "#664853", "#805b68"),
        "blue" to listOf("#7f9fc6", "#425876", "#546e91"),
        "mint" to listOf("#7fb09c", "#3f6356", "#517c6c"),
        "peach" to listOf("#c49276", "#5f463a", "#7a5b4b"),
        "lemon" to listOf("#bba35a", "#564d33", "#716645"),
        "beige" to listOf("#b5a184", "#54493c", "#6e6151"),
        "gray" to listOf("#9a95a1", "#45434a", "#5c5962"),
    )
    val LIGHT_CATS = listOf("#9e0000", "#86b4ec", "#edc67e", "#86cbae", "#b795d1", "#b9b4bf")
    val DARK_CATS = listOf("#ff9fa2", "#9cc8ff", "#ffd98a", "#9be3c4", "#d8b8f2", "#d9d5df")
    val KEYS: List<String> = BASE.keys.toList()
    fun name(key: String) = (BASE[key] ?: BASE.getValue("lavender"))[0]

    private fun channels(hex: String) = listOf(1, 3, 5).map { hex.substring(it, it + 2).toInt(16) }

    fun luminance(hex: String): Double {
        val v = channels(hex).map { it / 255.0 }.map { if (it <= 0.03928) it / 12.92 else ((it + 0.055) / 1.055).pow(2.4) }
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    }

    /** Python의 round와 같게: .5는 짝수 쪽으로 */
    private fun pyRound(x: Double): Int {
        val f = kotlin.math.floor(x)
        val d = x - f
        return when {
            d > 0.5 -> f.toInt() + 1
            d < 0.5 -> f.toInt()
            else -> if (f.toInt() % 2 == 0) f.toInt() else f.toInt() + 1
        }
    }

    fun mix(a: String, b: String, k: Double): String {
        val x = channels(a); val y = channels(b)
        return "#" + (0..2).joinToString("") { "%02x".format(pyRound(x[it] * (1 - k) + y[it] * k)) }
    }

    /** theme.make와 같다. own은 {"strong", "cell", "weekend", "ink"} 중 고른 것만. */
    fun make(key: String, dark: Boolean = false, own: JSONObject? = null): Map<String, Any> {
        val base = BASE[key] ?: BASE.getValue("lavender")
        var accent = base[1]; var primary = base[2]; var secondary = base[3]
        val d = DARK[key] ?: DARK.getValue("lavender")
        var we = d[0]; var soft = d[1]; var line = d[2]
        val strong = own?.optString("strong", "").orEmpty()
        if (strong.isNotEmpty()) {
            accent = strong
            primary = mix(accent, "#ffffff", .25); secondary = mix(accent, "#ffffff", .62)
            we = mix(accent, "#232326", .3); soft = mix(accent, "#232326", .7); line = mix(accent, "#232326", .55)
        }
        val t = mutableMapOf<String, Any>("key" to key, "name" to base[0], "dark" to dark, "strong" to accent)
        t["on_strong"] = if (luminance(accent) > .3) "#2a272e" else "#fbf9fd"
        if (dark) {
            t += mapOf("soft" to soft, "line" to line, "paper" to "#232326", "ink" to "#fbf9fd", "cell" to "#232326",
                "weekend" to we, "cats" to DARK_CATS, "off" to "#5a5760")
        } else {
            t += mapOf("soft" to secondary, "line" to primary, "paper" to "#ffffff", "ink" to "#35313a", "cell" to "#ffffff",
                "weekend" to secondary, "cats" to LIGHT_CATS, "off" to "#c9c4ce")
        }
        own?.optString("cell", "")?.takeIf { it.isNotEmpty() }?.let { t["cell"] = it }
        own?.optString("weekend", "")?.takeIf { it.isNotEmpty() }?.let { t["weekend"] = it }
        val text = own?.optString("ink", "")?.takeIf { it.isNotEmpty() } ?: t["ink"] as String
        for (part in listOf("cell", "weekend")) {  // 칸 색과 글자색이 비슷하면 자동으로 뒤집는다
            val a = luminance(t[part] as String); val b = luminance(text)
            val contrast = (maxOf(a, b) + 0.05) / (minOf(a, b) + 0.05)
            t[part + "_ink"] = if (contrast >= 3.6) text else if (a > 0.18) "#1e1a24" else "#fbf9fd"
        }
        return t
    }
}

/** 폰 화면에 쓰는 색. 모두 #rrggbb. */
data class Palette(
    val dark: Boolean, val accent: String, val onAccent: String, val soft: String, val line: String,
    val pale: String, val paper: String, val ink: String, val sub: String, val red: String, val blue: String,
    val green: String, val today: String, val hint: String, val fill: List<String>,
    val dots: List<String>,  // 분류 점 색 (위젯 달력)
) {
    companion object {
        const val CHIP_INK = "#35313a"  // 일정 칸 글자. 칸 색이 늘 연해서 진한 색

        @Suppress("UNCHECKED_CAST")
        fun from(t: Map<String, Any>): Palette {
            val dark = t["dark"] as Boolean
            val cats = t["cats"] as List<String>
            // 분류 색: PC는 점 색으로 쓰고, 폰은 칸을 칠하므로 밝은 화면에서는 연하게
            val fill = cats.mapIndexed { n, c -> if (dark) c else Theme.mix(c, "#ffffff", if (n == 0) .7 else .62) }
            val paper = t["cell"] as String; val ink = t["cell_ink"] as String; val soft = t["soft"] as String
            val accent = t["strong"] as String
            return Palette(
                dark, accent, t["on_strong"] as String, soft, t["line"] as String,
                Theme.mix(paper, soft, .45), paper, ink, Theme.mix(ink, paper, .38),
                if (dark) "#ff9fa2" else "#9e0000", if (dark) "#9cc8ff" else "#4a6e92", if (dark) "#9be3c4" else "#55705e",
                Theme.mix(accent, ink, .25), Theme.mix(ink, paper, .6), fill, cats,
            )
        }
    }
}
