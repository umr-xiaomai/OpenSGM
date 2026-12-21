<script setup lang="ts">
import { ArrowUpRight } from 'lucide-vue-next';
import { BENCHMARK } from '../data/opensgm';
import SiteLogo from './SiteLogo.vue';
import { UPSTREAM_REPO_LABEL, UPSTREAM_REPO_URL } from './links';
</script>

<template>
  <footer class="border-t border-border bg-muted/50">
    <div
      class="site-container flex flex-wrap items-center justify-between gap-x-6 gap-y-3 py-6"
    >
      <a href="#top" class="flex items-center gap-1.5" aria-label="OpenSGM home">
        <SiteLogo class="size-6 shrink-0" />
        <span class="font-display text-[17px] font-bold text-foreground">
          {{ BENCHMARK.name }}
        </span>
      </a>

      <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted-foreground">
        <span>v{{ BENCHMARK.version }}</span>
        <span>updated {{ BENCHMARK.updated }}</span>
        <a
          :href="UPSTREAM_REPO_URL"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex items-center gap-1 hover:text-foreground hover:underline"
        >
          {{ UPSTREAM_REPO_LABEL }} <ArrowUpRight class="size-3.5" />
        </a>
      </div>
    </div>
  </footer>
</template>
