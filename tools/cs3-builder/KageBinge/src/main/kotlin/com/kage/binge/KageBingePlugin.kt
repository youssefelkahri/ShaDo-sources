package com.kage.binge

import com.lagradost.cloudstream3.plugins.CloudstreamPlugin
import com.lagradost.cloudstream3.plugins.Plugin

@CloudstreamPlugin
class KageBingePlugin : Plugin() {
    override fun load() {
        registerMainAPI(KageBinge())
    }
}
