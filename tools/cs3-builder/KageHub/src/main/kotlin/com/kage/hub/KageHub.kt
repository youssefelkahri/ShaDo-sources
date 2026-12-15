package com.kage.hub

import com.lagradost.cloudstream3.*
import com.lagradost.cloudstream3.utils.ExtractorLink
import org.json.JSONObject

/**
 * Kage Hub: one source that lists works from the merged index (all.json on the catalog site) and plays
 * them through the user's own installed source plugins. A source that gets indexed shows up here by itself.
 */
class KageHub : MainAPI() {
    override var name = "Kage Hub"
    override var mainUrl = "https://youssefelkahri.github.io/ShaDo-sources"
    override var lang = "ar"
    override val hasMainPage = true
    override val hasQuickSearch = false
    override val supportedTypes = setOf(TvType.Movie, TvType.TvSeries, TvType.Anime)

    private class Src(val s: String, val u: String, val se: Int?)
    private class Work(val id: Long, val ty: String, val t: String, val y: String?, val p: String?, val src: List<Src>)

    @Volatile private var works: List<Work> = emptyList()
    @Volatile private var sites: List<String> = emptyList()
    private val labels = mapOf("moviebox" to "MovieBox", "cemafree" to "سيما فري", "almstba" to "المصطبة",
        "wyn" to "أهواك", "fasel" to "فاصل", "kageanime" to "كاجي أنمي")

    // Sections come from the sources that are in the index right now, so new ones appear by themselves.
    override val mainPage: List<MainPageData> by lazy {
        runCatching {
            val t = Thread { runCatching { ensureLoaded() } }
            t.start(); t.join(4000)
        }
        mainPageOf(*sectionList().toTypedArray())
    }

    private fun sectionList(): List<Pair<String, String>> {
        val l = mutableListOf("all" to "الكل", "movie" to "أفلام", "tv" to "مسلسلات", "multi" to "في أكثر من مصدر")
        sites.forEach { l += "src:$it" to (labels[it] ?: it) }
        return l
    }

    private fun ensureLoaded() {
        if (works.isNotEmpty()) return
        val txt = java.net.URL("$mainUrl/all.json").readText()
        val o = JSONObject(txt)
        sites = o.getJSONObject("sources").keys().asSequence().toList()
        val a = o.getJSONArray("works")
        works = (0 until a.length()).map { i ->
            val w = a.getJSONObject(i)
            val sa = w.getJSONArray("src")
            Work(w.getLong("id"), w.optString("ty"), w.optString("t"), w.optString("y").ifBlank { null },
                w.optString("p").ifBlank { null },
                (0 until sa.length()).map { j -> sa.getJSONObject(j).let { Src(it.optString("s"), it.optString("u"), if (it.has("se") && !it.isNull("se")) it.optInt("se") else null) } })
        }
    }

    private suspend fun data(): List<Work> { ensureLoaded(); return works }

    private fun poster(p: String?) = p?.let { "https://image.tmdb.org/t/p/w342$it" }
    private fun type(w: Work) = if (w.ty == "movie") TvType.Movie else TvType.TvSeries
    private fun url(w: Work) = "hub:${w.ty}:${w.id}"

    private fun card(w: Work): SearchResponse =
        if (w.ty == "movie") newMovieSearchResponse(w.t, url(w), TvType.Movie) { posterUrl = poster(w.p) }
        else newTvSeriesSearchResponse(w.t, url(w), TvType.TvSeries) { posterUrl = poster(w.p) }

    override suspend fun getMainPage(page: Int, request: MainPageRequest): HomePageResponse {
        val all = data()
        val d = request.data
        val list = when {
            d == "movie" -> all.filter { it.ty == "movie" }
            d == "tv" -> all.filter { it.ty != "movie" }
            d == "multi" -> all.filter { it.src.map { s -> s.s }.distinct().size > 1 }
            d.startsWith("src:") -> all.filter { w -> w.src.any { it.s == d.removePrefix("src:") } }
            else -> all
        }
        val size = 40
        val slice = list.drop((page - 1) * size).take(size)
        return newHomePageResponse(request.name, slice.map(::card), hasNext = list.size > page * size)
    }

    override suspend fun search(query: String): List<SearchResponse> {
        val q = query.trim().lowercase()
        if (q.length < 2) return emptyList()
        return data().filter { it.t.lowercase().contains(q) }.take(60).map(::card)
    }

    // sources are matched like Kage's index key: the provider's name without "Mk", its plugin file, or its site's first label
    private fun findApi(site: String): MainAPI? = APIHolder.allProviders.firstOrNull { a ->
        a !== this && (
            a.name.lowercase().replace(Regex("[^a-z0-9]"), "").removePrefix("mk") == site ||
            a.name == labels[site] ||
            (a.sourcePlugin ?: "").substringAfterLast('/').lowercase().removeSuffix(".cs3").removePrefix("mk") == site ||
            runCatching { java.net.URI(a.mainUrl).host.removePrefix("www.").substringBefore('.').lowercase() }.getOrNull() == site)
    }

    private fun pack(site: String, d: String) = "hub|$site|$d"

    private suspend fun note(w: Work, url: String, why: String): LoadResponse =
        if (w.ty == "movie") newMovieLoadResponse(w.t, url, TvType.Movie, "") { posterUrl = poster(w.p); plot = why }
        else newTvSeriesLoadResponse(w.t, url, TvType.TvSeries, emptyList<Episode>()) { posterUrl = poster(w.p); plot = why }

    override suspend fun load(url: String): LoadResponse? {
        // the app puts the site's address in front of a relative url, so the id is read from the end
        val m = Regex("""hub:(movie|tv):(\d+)""").find(url) ?: return null
        val w = data().firstOrNull { it.ty == m.groupValues[1] && it.id.toString() == m.groupValues[2] } ?: return null
        val why = StringBuilder()
        // a series split into one page per season by its source: every season is loaded and the episodes are joined, season by season
        if (w.ty != "movie" && w.src.count { it.se != null } > 1) {
            val eps = mutableListOf<Episode>(); val seen = mutableSetOf<Int>(); var info: LoadResponse? = null
            for (s in w.src.filter { it.se != null }.sortedBy { it.se }) {
                if (s.se in seen) continue
                val api = findApi(s.s) ?: continue
                val r = runCatching { api.load(s.u) }.getOrNull() as? TvSeriesLoadResponse ?: continue
                if (info == null) info = r
                seen += s.se!!
                r.episodes.forEach { e -> eps += newEpisode(pack(s.s, e.data)) {
                    name = e.name; season = s.se; episode = e.episode; posterUrl = e.posterUrl; description = e.description } }
            }
            val i = info
            if (i != null && eps.isNotEmpty()) return newTvSeriesLoadResponse(w.t, url, TvType.TvSeries, eps) {
                posterUrl = poster(w.p) ?: i.posterUrl; plot = i.plot; year = w.y?.toIntOrNull() ?: i.year; tags = i.tags
            }
        }
        // a series whose first source shows it as one film (no episodes parsed) is kept as a last resort; the next source is tried first
        var spare: Pair<String, MovieLoadResponse>? = null
        for (s in w.src) {
            val api = findApi(s.s)
            if (api == null) { why.append("المصدر ${labels[s.s] ?: s.s}: الإضافة غير مثبتة\n"); continue }
            val r = try { api.load(s.u) } catch (e: Throwable) { why.append("${api.name}: ${e.message ?: e.javaClass.simpleName}\n"); null }
            if (r == null) { if (!why.endsWith("\n")) why.append("\n"); continue }
            val nm = w.t
            val pst = poster(w.p) ?: r.posterUrl
            when (r) {
                is MovieLoadResponse -> if (w.ty != "movie") { if (spare == null) spare = s.s to r; why.append("${api.name}: عُرض كفيلم\n") } else return newMovieLoadResponse(nm, url, TvType.Movie, pack(s.s, r.dataUrl)) {
                    posterUrl = pst; plot = r.plot; year = w.y?.toIntOrNull() ?: r.year; tags = r.tags
                }
                is TvSeriesLoadResponse -> return newTvSeriesLoadResponse(nm, url, TvType.TvSeries,
                    r.episodes.map { e -> newEpisode(pack(s.s, e.data)) {
                        name = e.name; season = e.season; episode = e.episode; posterUrl = e.posterUrl; description = e.description } }) {
                    posterUrl = pst; plot = r.plot; year = w.y?.toIntOrNull() ?: r.year; tags = r.tags
                }
                is AnimeLoadResponse -> return newAnimeLoadResponse(nm, url, TvType.Anime) {
                    posterUrl = pst; plot = r.plot; year = w.y?.toIntOrNull() ?: r.year; tags = r.tags
                    r.episodes.forEach { (st, eps) ->
                        addEpisodes(st, eps.map { e -> newEpisode(pack(s.s, e.data)) {
                            name = e.name; season = e.season; episode = e.episode; posterUrl = e.posterUrl; description = e.description } })
                    }
                }
                else -> why.append("${api.name}: نوع صفحة غير مدعوم\n")
            }
        }
        spare?.let { (site, r) -> return newMovieLoadResponse(w.t, url, TvType.Movie, pack(site, r.dataUrl)) {
            posterUrl = poster(w.p) ?: r.posterUrl; plot = r.plot; year = w.y?.toIntOrNull() ?: r.year; tags = r.tags } }
        val have = APIHolder.allProviders.filter { it !== this }.joinToString("، ") { it.name }
        return note(w, url, "تعذّر الفتح من كل المصادر:\n$why\nالإضافات الظاهرة للهب: $have")
    }

    override suspend fun loadLinks(data: String, isCasting: Boolean, subtitleCallback: (SubtitleFile) -> Unit,
                                   callback: (ExtractorLink) -> Unit): Boolean {
        val i = data.indexOf("hub|")
        if (i < 0) return false
        val p = data.substring(i).split("|", limit = 3)
        if (p.size < 3) return false
        val api = findApi(p[1]) ?: return false
        return api.loadLinks(p[2], isCasting, subtitleCallback, callback)
    }
}
