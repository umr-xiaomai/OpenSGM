<script setup lang="ts">
import { ArrowDownRight, Terminal } from 'lucide-vue-next';
import SiteLogo from './SiteLogo.vue';
import { BENCHMARK, BOARDS, DEFAULT_BOARD, MODEL_COUNT, SHIPPED_BOARDS, findBoard, fmtCount } from '../data/opensgm';

const episodes = findBoard(DEFAULT_BOARD)?.n;
</script>

<template>
  <section id="top" class="hero-layout band-section">
    <div class="min-w-0">
      <h1 class="flex items-center gap-1 font-display text-[45px] leading-none min-[480px]:text-[52px] sm:gap-2 sm:text-[64px] lg:text-[88px]">
        <SiteLogo class="size-[1.05em] shrink-0" />
        <span>{{ BENCHMARK.name }}</span>
      </h1>
      <p class="mt-3 text-[17px] leading-snug text-foreground sm:text-[19px]">
        Independent Self-Growing Models Benchmark
      </p>
      <p class="mt-2 max-w-[41rem] text-[14px] leading-relaxed text-muted-foreground sm:text-[15px]">
        Static baselines, retrieval context, adapters and self-growing models face the same
        acquisition, retention, growth, skill, edit integrity and honesty tracks, with shared
        ground truth and a frozen evaluation framework.
      </p>
      <div class="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] font-semibold">
        <a href="#leaderboard" class="inline-flex min-h-8 items-center gap-1.5 text-brand hover:underline">
          Explore leaderboard <ArrowDownRight class="size-3.5" />
        </a>
        <a href="#repro" class="inline-flex min-h-8 items-center gap-1.5 hover:underline">
          Reproduce results <Terminal class="size-3.5" />
        </a>
      </div>
    </div>

    <ul class="hero-meta text-[13px] text-muted-foreground">
      <li><strong>{{ MODEL_COUNT }}</strong> models</li>
      <li><strong>{{ SHIPPED_BOARDS.length }} / {{ BOARDS.length }}</strong> boards scored</li>
      <li v-if="episodes != null"><strong>{{ fmtCount(episodes) }}</strong> episodes{{ SHIPPED_BOARDS.length ? '' : ' planned' }}</li>
      <li>Framework <strong>{{ BENCHMARK.framework }}</strong></li>
    </ul>
  </section>
</template>

<style scoped>
.hero-layout {
  display: grid;
  gap: 16px;
  padding-block: 36px 25px;
}

.hero-meta {
  display: flex;
  flex-wrap: wrap;
  column-gap: 24px;
  row-gap: 8px;
}

.hero-meta strong { color: var(--foreground); font-weight: 600; }

@media (min-width: 1024px) {
  .hero-layout { padding-block: 40px 28px; }
}

@media (max-width: 639px) {
  .hero-layout { padding-block: 24px 19px; row-gap: 12px; }
  .hero-meta { column-gap: 16px; }
}

@media (max-width: 359px) {
  .hero-layout { padding-block: 19px 14px; row-gap: 8px; }
}
</style>
