<script setup lang="ts">
import { ArrowUpRight, Hourglass } from 'lucide-vue-next';
import { BENCHMARK, fmtPct, getOverallLeader } from '../data/opensgm';

const leader = getOverallLeader();
</script>

<template>
  <aside class="benchmark-brief" aria-label="Benchmark summary">
    <div v-if="leader" class="brief-row">
      <div class="min-w-0">
        <div class="mb-1 text-xs font-semibold text-brand">Top overall performer</div>
        <div class="break-words text-[15px] font-semibold">{{ leader.label }}</div>
        <div class="mt-1 text-[13px] text-muted-foreground">Overall score</div>
      </div>
      <span class="text-[23px] font-semibold tabular-nums">{{ fmtPct(leader.value) }}</span>
    </div>
    <div v-else class="brief-row" data-empty-summary>
      <div class="min-w-0">
        <div class="mb-1 text-xs font-semibold text-brand">Awaiting results</div>
        <div class="text-[15px] font-semibold">No measured runs yet</div>
        <div class="mt-1 text-[13px] leading-relaxed text-muted-foreground">
          Every board is pending. Aggregate report artifacts with
          <span class="font-mono text-[12px] text-foreground/80">build_site_data.py</span>
          to publish scores.
        </div>
      </div>
      <span class="icon-button" aria-hidden="true"><Hourglass class="size-4" /></span>
    </div>
    <a href="#protocol" class="brief-row group">
      <div class="min-w-0">
        <div class="mb-1 text-xs font-semibold text-brand">Frozen benchmark</div>
        <div class="text-[15px] font-semibold group-hover:underline">{{ BENCHMARK.framework }} protocol</div>
        <div class="mt-1 text-[13px] leading-relaxed text-muted-foreground">
          Deterministic scoring &middot; 1,000 bootstrap draws &middot; No LLM judge
        </div>
      </div>
      <span class="icon-button"><ArrowUpRight class="size-4" /></span>
    </a>
  </aside>
</template>

<style scoped>
.brief-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  padding-block: 13px;
  border-bottom: 1px solid var(--border);
}

@media (min-width: 640px) and (max-width: 1023px) {
  .benchmark-brief { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }
  .brief-row { border-bottom: 0; }
}
</style>
