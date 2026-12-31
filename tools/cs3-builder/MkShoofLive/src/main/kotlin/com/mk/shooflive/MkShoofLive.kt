package com.mk.shooflive

import com.lagradost.cloudstream3.*
import com.lagradost.cloudstream3.utils.*
import com.lagradost.cloudstream3.utils.AppUtils.tryParseJson
import java.net.URLEncoder
import org.jsoup.nodes.Document
import org.jsoup.nodes.Element

/** شوف لايف: القائمة والبحث من الموقع، والسيرفرات من قائمة مشغله (sp-data). */
class MkShoofLive : MainAPI() {
    override var mainUrl = "https://shooflive.cloud"
    override var name = "شوف لايف"
    override var lang = "ar"
    override val hasMainPage = true
    override val supportedTypes = setOf(TvType.TvSeries, TvType.Movie)

    override val mainPage =
        mainPageOf(
            "turkish-series" to "مسلسلات تركية",
            "dubbed-series" to "مسلسلات مدبلجة",
            "arabic-series" to "مسلسلات عربية",
            "ramadan-series-2026" to "رمضان 2026",
            "foreign-series" to "مسلسلات أجنبية",
            "asian-series" to "مسلسلات آسيوية",
            "films" to "أفلام",
            "arabic-movies" to "أفلام عربية",
            "turkish-movies" to "أفلام تركية",
            "foreign-movies" to "أفلام أجنبية",
            "animation-movies" to "أفلام أنيميشن",
        )

    private val agent = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    private val headers
        get() = mapOf("User-Agent" to agent, "Accept-Language" to "ar,en;q=0.8", "Referer" to "$mainUrl/")

    private fun origin(url: String) = Regex("^https?://[^/]+").find(url)?.value.orEmpty()

    private fun Element.picture(): String? =
        selectFirst("img")?.let { i ->
            listOf("data-src", "src").map { i.attr(it) }.firstOrNull { it.isNotBlank() && !it.startsWith("data:") }?.let { fixUrl(it) }
        }

    private fun cards(d: Document): List<SearchResponse> =
        d.select("main article a[href*=/series/], main article a[href*=/movies/]")
            .mapNotNull { a ->
                val title = a.attr("title").ifBlank { a.selectFirst("bdi")?.text().orEmpty() }.trim()
                if (title.isEmpty()) return@mapNotNull null
                val url = fixUrl(a.attr("href"))
                val picture = a.picture()
                if ("/movies/" in url) newMovieSearchResponse(title, url, TvType.Movie) { posterUrl = picture }
                else newTvSeriesSearchResponse(title, url, TvType.TvSeries) { posterUrl = picture }
            }
            .distinctBy { it.url }

    override suspend fun getMainPage(page: Int, request: MainPageRequest): HomePageResponse {
        val d = app.get("$mainUrl/${request.data}/" + if (page > 1) "page/$page/" else "", headers = headers).document
        val more = d.selectFirst("a[href*=/page/${page + 1}/]") != null
        return newHomePageResponse(HomePageList(request.name, cards(d), isHorizontalImages = true), more)
    }

    override suspend fun search(query: String): List<SearchResponse> =
        cards(app.get("$mainUrl/search/?keywords=" + URLEncoder.encode(query, "UTF-8"), headers = headers).document)

    private val episodeOf = Regex("الحلقة\\s*(\\d+)")
    private val seasonOf = Regex("الموسم\\s*(\\d+)")

    override suspend fun load(url: String): LoadResponse {
        val d = app.get(url, headers = headers).document
        fun meta(p: String) = d.selectFirst("meta[property=$p]")?.attr("content")?.takeIf { it.isNotBlank() }
        val title = d.selectFirst("main h1")?.text()?.trim().orEmpty().ifEmpty { meta("og:title").orEmpty() }
        val picture = (d.selectFirst("img.sv-cv")?.attr("src")?.takeIf { it.isNotBlank() } ?: meta("og:image"))?.let { fixUrl(it) }
        val story = d.selectFirst("#kz-story")?.text() ?: meta("og:description")
        val born = d.selectFirst("li[title=سنة الإصدار]")?.text()?.trim()?.toIntOrNull()
        val who =
            d.select("#kz-cast a[href*=/actor/]").mapNotNull { a ->
                val n = a.attr("title").ifBlank { a.selectFirst("b")?.text().orEmpty() }.trim()
                if (n.isEmpty()) null else ActorData(Actor(n, a.picture()), roleString = a.selectFirst("small")?.text())
            }
        if ("/movies/" in url)
            return newMovieLoadResponse(title, url, TvType.Movie, url) {
                posterUrl = picture
                plot = story
                year = born
                actors = who
            }
        val list =
            d.select("#episodes a[href*=/episode/]")
                .mapNotNull { a ->
                    val t = a.attr("title")
                    val n = a.attr("data-ep").toIntOrNull() ?: episodeOf.find(t)?.groupValues?.get(1)?.toIntOrNull() ?: return@mapNotNull null
                    newEpisode(fixUrl(a.attr("href"))) {
                        name = "الحلقة $n"
                        season = seasonOf.find(t)?.groupValues?.get(1)?.toIntOrNull() ?: 1
                        episode = n
                        posterUrl = a.picture()
                    }
                }
                .distinctBy { it.season to it.episode }
                .sortedWith(compareBy({ it.season }, { it.episode }))
        return newTvSeriesLoadResponse(title, url, TvType.TvSeries, list) {
            posterUrl = picture
            plot = story
            year = born
            actors = who
        }
    }

    data class Server(val name: String? = null, val src: String? = null)

    data class Servers(val servers: List<Server>? = null)

    override suspend fun loadLinks(
        data: String,
        isCasting: Boolean,
        subtitleCallback: (SubtitleFile) -> Unit,
        callback: (ExtractorLink) -> Unit,
    ): Boolean {
        val page = app.get(data.trimEnd('/') + "/servers/", headers = headers).document
        val frames =
            page.select(".player-frame iframe, .wp-pl iframe, main iframe").map { it.attr("src").ifBlank { it.attr("data-src") } }
                .filter { it.isNotBlank() && "youtube" !in it }
                .map { fixUrl(it) }
                .distinct()
        var any = false
        val hand: (ExtractorLink) -> Unit = {
            any = true
            callback(it)
        }
        for (f in frames) {
            val inside = runCatching { app.get(f, headers = headers).document }.getOrNull()
            val all =
                tryParseJson<Servers>(inside?.selectFirst("#sp-data")?.data())
                    ?.servers
                    .orEmpty()
                    .mapNotNull { s -> s.src?.takeIf { it.startsWith("http") }?.let { (s.name ?: name) to it } }
                    .distinctBy { it.second }
                    .ifEmpty { older(f, inside) }
                    .ifEmpty { listOf(name to f) }
            all.amap { (n, u) -> runCatching { server(n, u, origin(f) + "/", subtitleCallback, hand) } }
        }
        return any
    }

    private fun held(d: Document?) = d?.select("iframe[src^=http]")?.map { it.attr("src") }?.firstOrNull { "/albaplayer/" !in it }

    /** The older player of the site: the first server stands in its page, each of the others on a page of its own. */
    private suspend fun older(f: String, d: Document?): List<Pair<String, String>> {
        val first = held(d) ?: return emptyList()
        val rest =
            d?.select("a[href*=serv=]").orEmpty().distinctBy { it.attr("href") }.amap { a ->
                runCatching { held(app.get(fixUrl(a.attr("href")), headers = headers + ("Referer" to f)).document) }.getOrNull()?.let {
                    a.text().ifBlank { name } to it
                }
            }
        return (listOf(name to first) + rest.filterNotNull()).reversed().distinctBy { it.second }.reversed()
    }

    private val film = Regex("https?:[^\"'\\\\\\s]+\\.(?:m3u8|mp4)[^\"'\\\\\\s]*")

    /** Most of the site's servers are one player: its page holds the address, packed or plain. The others are left to the app. */
    private suspend fun server(
        label: String,
        url: String,
        from: String,
        subtitleCallback: (SubtitleFile) -> Unit,
        callback: (ExtractorLink) -> Unit,
    ) {
        if ("/embed-" in url) {
            val text = app.get(url, headers = mapOf("User-Agent" to agent, "Referer" to from)).text
            val plain = text + "\n" + (runCatching { getAndUnpack(text) }.getOrNull().orEmpty())
            val found = film.findAll(plain.replace("\\/", "/")).map { it.value }.filter { "/embed" !in it }.distinct().toList()
            for (x in found) callback(
                newExtractorLink(name, "$name - $label", x, if (".m3u8" in x) ExtractorLinkType.M3U8 else ExtractorLinkType.VIDEO) {
                    referer = origin(url) + "/"
                    headers = mapOf("User-Agent" to agent)
                }
            )
            if (found.isNotEmpty()) return
        }
        loadExtractor(url, from, subtitleCallback, callback)
    }
}
