package com.kage.binge

import com.lagradost.cloudstream3.*
import com.lagradost.cloudstream3.network.WebViewResolver
import com.lagradost.cloudstream3.utils.ExtractorLink
import com.lagradost.cloudstream3.utils.M3u8Helper
import org.json.JSONObject

/**
 * Binge (test): a source that needs NO index and NO matching — the work is a TMDB number, and bingeapi.st plays any TMDB number.
 * The list, search and pages come from TMDB; the link is taken by loading bingeapi's embed page in a hidden WebView (the phone
 * acts as the browser, like the site expects) and catching the .m3u8 the page asks for.
 */
class KageBinge : MainAPI() {
    override var name = "Binge"
    override var mainUrl = "https://bingeapi.st"
    override var lang = "multi"
    override val hasMainPage = true
    override val supportedTypes = setOf(TvType.Movie, TvType.TvSeries)

    private val tmdb = "https://api.themoviedb.org/3"
    private val key = "c6b6599c1d9420b75e1843d2af15cf1b"
    private val img = "https://image.tmdb.org/t/p/"

    override val mainPage = mainPageOf(
        "trending/movie/week" to "أفلام رائجة",
        "trending/tv/week" to "مسلسلات رائجة",
        "movie/top_rated" to "أفلام الأعلى تقييمًا",
        "tv/top_rated" to "مسلسلات الأعلى تقييمًا",
    )

    private suspend fun get(path: String, extra: String = ""): JSONObject =
        JSONObject(app.get("$tmdb/$path?api_key=$key&language=ar$extra").text)

    private fun card(o: JSONObject, kind: String): SearchResponse? {
        val id = o.optInt("id").takeIf { it > 0 } ?: return null
        val title = o.optString("title").ifBlank { o.optString("name") }.ifBlank { return null }
        val poster = o.optString("poster_path").takeIf { it.startsWith("/") }?.let { img + "w342" + it }
        val year = (o.optString("release_date").ifBlank { o.optString("first_air_date") }).take(4).toIntOrNull()
        val url = if (kind == "movie") "$mainUrl/embed/movie/$id" else "$mainUrl/embed/tv/$id/1/1" // a real page of the site, so opening it in a browser shows the player
        return if (kind == "movie") newMovieSearchResponse(title, url, TvType.Movie) { posterUrl = poster; this.year = year }
        else newTvSeriesSearchResponse(title, url, TvType.TvSeries) { posterUrl = poster; this.year = year }
    }

    override suspend fun getMainPage(page: Int, request: MainPageRequest): HomePageResponse {
        val kind = if (request.data.contains("tv")) "tv" else "movie"
        val arr = get(request.data, "&page=$page").optJSONArray("results")
        val list = (0 until (arr?.length() ?: 0)).mapNotNull { card(arr!!.getJSONObject(it), kind) }
        return newHomePageResponse(request.name, list, hasNext = list.isNotEmpty())
    }

    override suspend fun search(query: String): List<SearchResponse> {
        val arr = get("search/multi", "&query=" + java.net.URLEncoder.encode(query, "UTF-8")).optJSONArray("results")
        return (0 until (arr?.length() ?: 0)).mapNotNull { i ->
            val o = arr!!.getJSONObject(i)
            when (o.optString("media_type")) { "movie" -> card(o, "movie"); "tv" -> card(o, "tv"); else -> null }
        }
    }

    override suspend fun load(url: String): LoadResponse? {
        // every address is a full https one: the app puts the site's name in front of anything that does not start with http
        val m = Regex("""/embed/(movie|tv)/(\d+)""").find(url) ?: return null
        val kind = m.groupValues[1]; val id = m.groupValues[2]
        val o = get("$kind/$id")
        val title = o.optString("title").ifBlank { o.optString("name") }
        val poster = o.optString("poster_path").takeIf { it.startsWith("/") }?.let { img + "w500" + it }
        val back = o.optString("backdrop_path").takeIf { it.startsWith("/") }?.let { img + "w1280" + it }
        val plot = o.optString("overview")
        val year = (o.optString("release_date").ifBlank { o.optString("first_air_date") }).take(4).toIntOrNull()
        if (kind == "movie") return newMovieLoadResponse(title, url, TvType.Movie, "$mainUrl/embed/movie/$id") {
            posterUrl = poster; backgroundPosterUrl = back; this.plot = plot; this.year = year
        }
        val seasons = o.optJSONArray("seasons")
        val eps = mutableListOf<Episode>()
        for (i in 0 until (seasons?.length() ?: 0)) {
            val n = seasons!!.getJSONObject(i).optInt("season_number")
            if (n < 1) continue // the player has no season 0
            val s = runCatching { get("tv/$id/season/$n") }.getOrNull()?.optJSONArray("episodes") ?: continue
            for (j in 0 until s.length()) {
                val e = s.getJSONObject(j); val num = e.optInt("episode_number")
                eps += newEpisode("$mainUrl/embed/tv/$id/$n/$num") {
                    name = e.optString("name"); season = n; episode = num
                    this.posterUrl = e.optString("still_path").takeIf { it.startsWith("/") }?.let { img + "w300" + it }
                    description = e.optString("overview").ifBlank { null }
                }
            }
        }
        return newTvSeriesLoadResponse(title, url, TvType.TvSeries, eps) {
            posterUrl = poster; backgroundPosterUrl = back; this.plot = plot; this.year = year
        }
    }

    override suspend fun loadLinks(data: String, isCasting: Boolean, subtitleCallback: (SubtitleFile) -> Unit,
                                   callback: (ExtractorLink) -> Unit): Boolean {
        val embed = data.takeIf { it.contains("/embed/") } ?: return false
        // a hidden page does not start a video by itself: autoplay is asked in the address, and a small script presses play (muted)
        // until the page asks for its playlist; the WebView hands back the first .m3u8 address it sees
        val play = """(function(){var n=0;var t=setInterval(function(){n++;if(n>40){clearInterval(t);return;}
            var v=document.querySelector('video');if(v){v.muted=true;var p=v.play();if(p&&p.catch)p.catch(function(){});}
            var b=document.querySelector('.vjs-big-play-button,.plyr__control--overlaid,[class*="big-play"],[class*="start"] button,button[aria-label*="lay"]');
            if(b)b.click();},700);})();"""
        val found = runCatching {
            app.get("$embed?autoplay=1", referer = "https://bingeapi.com/",
                interceptor = WebViewResolver(Regex("""\.m3u8"""), useOkhttp = false, script = play, timeout = 40_000L)).url
        }.getOrNull() ?: return false
        if (!found.contains(".m3u8")) return false
        M3u8Helper.generateM3u8(name, found, "$mainUrl/").forEach(callback)
        return true
    }
}
