<script setup lang="ts">
import { computed } from 'vue';
import { fmtCi, fmtCoverage, fmtPct, modelColor, type BoardRow } from '../data/opensgm';

const props = defineProps<{ rows: BoardRow[] }>();
const metrics = [
  { id: 'accuracy', title: 'Score', note: 'Accuracy over covered episodes', color: 'var(--brand)' },
  { id: 'ci', title: '95% Confidence Interval', note: 'Bootstrap range and point estimate', color: 'var(--color-starlife)' },
  { id: 'coverage', title: 'Coverage', note: 'Share of episodes with a scorable answer', color: 'var(--color-zhipu)' },
] as const;

const percentageScale = [0, 25, 50, 75, 100];
const ciScale = computed(() => {
  const endpoints = props.rows.flatMap((row) => row.ci?.map((p) => p * 100) ?? []);
  if (!endpoints.length) return percentageScale;
  const min = Math.min(...endpoints);
  const max = Math.max(...endpoints);
  const step = [1, 2, 5, 10, 20, 25].find((size) => Math.ceil(max / size) - Math.floor(min / size) <= 4) ?? 25;
  const low = Math.max(0, Math.floor(min / step) * step - (min === max && min > 0 ? step : 0));
  const high = Math.min(100, Math.max(low + step, Math.ceil(max / step) * step));
  return Array.from({ length: (high - low) / step + 1 }, (_, i) => low + i * step);
});

function ciPosition(value: number) {
  const first = ciScale.value[0];
  const last = ciScale.value[ciScale.value.length - 1];
  return (value * 100 - first) / (last - first) * 100;
}

const barHeight = (value: number | null) => `${Math.max(0, Math.min(1, value ?? 0)) * 100}%`;
</script>

<template>
  <div data-leaderboard-bars class="metrics-grid">
    <figure v-for="metric in metrics" :key="metric.id" :data-metric="metric.id" class="metric-panel">
      <figcaption>
        <h4 class="flex items-center gap-2.5 font-display text-[21px] leading-tight sm:text-[24px]">
          <span class="size-3 shrink-0" :style="{ background: metric.color }" aria-hidden="true" />
          {{ metric.title }}
        </h4>
        <p class="mt-1.5 text-[12px] leading-snug text-muted-foreground">{{ metric.note }}</p>
      </figcaption>

      <div class="plot" :style="{ '--model-count': rows.length }">
        <div class="plot-grid" aria-hidden="true">
          <div
            v-for="(tick, i) in metric.id === 'ci' ? ciScale : percentageScale"
            :key="tick"
            class="plot-rule"
            :style="{ bottom: `${i / ((metric.id === 'ci' ? ciScale : percentageScale).length - 1) * 100}%` }"
          ><span>{{ tick }}%</span></div>
        </div>

        <div
          v-for="row in rows"
          :key="row.id"
          class="plot-model"
          :data-bar-row="metric.id === 'accuracy' ? '' : undefined"
          :data-model-id="row.id"
          :data-value="metric.id === 'accuracy' ? fmtPct(row.value) : undefined"
          :data-writes-weights="String(row.writesWeights)"
          :style="{ '--model-color': modelColor(row.id) }"
          :title="`${row.label}: ${metric.id === 'accuracy' ? fmtPct(row.value) : metric.id === 'coverage' ? fmtCoverage(row.coverage) : fmtCi(row.ci)}`"
        >
          <div class="plot-mark" aria-hidden="true">
            <template v-if="metric.id === 'ci'">
              <template v-if="row.ci">
                <span
                  data-ci-range
                  class="interval"
                  :style="{ bottom: `${ciPosition(row.ci[0])}%`, height: `${ciPosition(row.ci[1]) - ciPosition(row.ci[0])}%` }"
                ></span>
                <span data-ci-point class="estimate" :style="{ bottom: `${ciPosition(row.value)}%` }"></span>
              </template>
            </template>
            <template v-else>
              <span class="plot-value" :data-bar-value="metric.id === 'accuracy' ? '' : undefined" :style="{ bottom: barHeight(metric.id === 'accuracy' ? row.value : row.coverage) }">
                {{ metric.id === 'accuracy' ? fmtPct(row.value) : fmtCoverage(row.coverage) }}
              </span>
              <span data-bar-fill class="plot-bar" :style="{ height: barHeight(metric.id === 'accuracy' ? row.value : row.coverage) }"></span>
            </template>
          </div>
          <div class="plot-label">
            {{ row.label }}
            <span class="sr-only">: {{ metric.id === 'accuracy' ? fmtPct(row.value) : metric.id === 'coverage' ? fmtCoverage(row.coverage) : fmtCi(row.ci) }}</span>
          </div>
        </div>
      </div>
    </figure>
  </div>
</template>

<style scoped>
.metrics-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}

@media (min-width: 700px) and (max-width: 1099px) {
  .metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (min-width: 1100px) {
  .metrics-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

.metric-panel {
  min-width: 0;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 16px 12px 15px;
  background: var(--card);
}

.plot {
  --plot-height: 151px;
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--model-count), minmax(0, 1fr));
  margin: 27px 1px 0 32px;
}

.plot-grid { position: absolute; inset: 0 0 auto; height: var(--plot-height); }
.plot-rule { position: absolute; right: 0; left: 0; border-top: 1px dashed var(--border); }
.plot-rule:first-child { border-top-style: solid; }
.plot-rule span { position: absolute; right: calc(100% + 5px); transform: translateY(-55%); font-size: 10px; color: var(--muted-foreground); }
.plot-model { position: relative; min-width: 0; }
.plot-mark { position: relative; height: var(--plot-height); }
.plot-bar, .interval, .estimate, .plot-value { position: absolute; left: 50%; transform: translateX(-50%); }
.plot-bar { bottom: 0; width: min(62%, 49px); border-radius: 4px 4px 0 0; background: var(--model-color); opacity: 0.86; }
.plot-model:hover .plot-bar { opacity: 1; }
.plot-value { margin-bottom: 3px; font-size: 10px; line-height: 1.1; font-variant-numeric: tabular-nums; white-space: nowrap; }
.interval { width: 15px; min-height: 2px; border-block: 2px solid var(--model-color); }
.interval::before { position: absolute; inset: -1px auto -1px 50%; width: 2px; transform: translateX(-50%); background: var(--model-color); content: ''; }
.estimate { width: 9px; height: 9px; transform: translate(-50%, 50%); border: 1px solid var(--card); border-radius: 50%; background: var(--model-color); }
.plot-label { margin: 8px 1px 0; text-align: center; font-size: 10px; line-height: 1.25; overflow-wrap: anywhere; }

@media (min-width: 480px) {
  .metric-panel { padding-inline: 16px; }
  .plot-label { font-size: 11px; }
}
</style>
