package com.kage.hub

import com.lagradost.cloudstream3.plugins.CloudstreamPlugin
import com.lagradost.cloudstream3.plugins.Plugin

@CloudstreamPlugin
class KageHubPlugin : Plugin() {
    override fun load() {
        registerMainAPI(KageHub())
    }
}
