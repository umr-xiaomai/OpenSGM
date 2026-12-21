<script setup lang="ts">
import { ref } from 'vue';
import { Check, ChevronDown, ChevronUp, Copy } from 'lucide-vue-next';
import { fmtCi, fmtCoverage, fmtPct, getModelSuiteScores, isIncompleteCoverage, modelColor, modelProvider, type BoardRow } from '../data/opensgm';

defineProps<{
  selectedModelIds: string[];
  rows: BoardRow[];
  ranks: Map<string, number>;
}>();

const emit = defineEmits<{ toggleSelectModel: [row: BoardRow] }>();
const expandedRows = ref(new Set<string>());
const copiedModelId = ref<string | null>(null);

function toggleExpand(id: string) {
  if (!expandedRows.value.delete(id)) expandedRows.value.add(id);
}

async function copyModelId(id: string) {
  try {
    await navigator.clipboard.writeText(id);
    copiedModelId.value = id;
    window.setTimeout(() => {
      if (copiedModelId.value === id) copiedModelId.value = null;
    }, 1500);
  } catch {
    copiedModelId.value = null;
  }
}
</script>

<template>
  <div class="relative overflow-x-auto rounded-lg border border-border" tabindex="0" role="region" aria-label="Model results table">
    <table data-leaderboard-table class="w-full min-w-[900px] border-collapse text-left text-[13px] tabular-nums">
      <thead class="border-b border-border bg-muted text-[12px] text-muted-foreground">
        <tr>
          <th scope="col" class="w-11 px-3 py-2.5 text-center"><span class="sr-only">Select</span></th>
          <th scope="col" class="w-12 px-2 py-2.5 text-center">Rank</th>
          <th scope="col" class="px-3 py-2.5">Model / Provider</th>
          <th scope="col" class="w-[16%] px-3 py-2.5">Score</th>
          <th scope="col" class="px-3 py-2.5">95% Bootstrap CI</th>
          <th scope="col" class="px-3 py-2.5 text-right">Coverage</th>
          <th scope="col" class="px-3 py-2.5">Mechanism</th>
          <th scope="col" class="px-3 py-2.5"><span class="sr-only">Details</span></th>
        </tr>
      </thead>
      <tbody class="divide-y divide-border">
        <template v-for="row in rows" :key="row.id">
          <tr
            data-leaderboard-row
            :data-model-id="row.id"
            :data-writes-weights="String(row.writesWeights)"
            class="group hover:bg-muted/50"
            :class="{ 'bg-muted/70': selectedModelIds.includes(row.id) }"
          >
            <td class="px-3 py-3 text-center">
              <input type="checkbox" class="size-4 cursor-pointer align-middle accent-foreground" :checked="selectedModelIds.includes(row.id)" :aria-label="`Select ${row.label} for comparison`" @change="emit('toggleSelectModel', row)" />
            </td>
            <td class="px-2 py-3 text-center font-medium text-muted-foreground" :class="{ 'text-brand': ranks.get(row.id) === 1 }">{{ ranks.get(row.id) }}</td>
            <th scope="row" class="px-3 py-3 font-normal">
              <div class="flex items-center gap-2">
                <span class="size-2 shrink-0" :style="{ background: modelColor(row.id) }" aria-hidden="true" />
                <div class="min-w-0">
                  <div class="flex items-center gap-1.5">
                    <button type="button" class="text-left font-semibold hover:underline" :aria-expanded="expandedRows.has(row.id)" @click="toggleExpand(row.id)">{{ row.label }}</button>
                    <button type="button" class="shrink-0 rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground" :title="copiedModelId === row.id ? 'Copied' : 'Copy model ID'" :aria-label="`Copy model ID for ${row.label}`" @click="copyModelId(row.id)">
                      <Check v-if="copiedModelId === row.id" class="size-3" /><Copy v-else class="size-3" />
                    </button>
                  </div>
                  <span class="mt-0.5 block text-[12px] text-muted-foreground">{{ modelProvider(row.id) }}</span>
                </div>
              </div>
            </th>
            <td class="px-3 py-3">
              <span class="font-semibold">{{ fmtPct(row.value) }}</span>
              <div class="mt-1.5 h-1 w-full max-w-36 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                <div class="h-full" :style="{ width: `${row.value * 100}%`, background: modelColor(row.id) }" />
              </div>
            </td>
            <td class="px-3 py-3 whitespace-nowrap">
              {{ fmtCi(row.ci) }}
              <span v-if="row.ci" class="mt-0.5 block text-[11px] text-muted-foreground">&plusmn;{{ fmtPct((row.ci[1] - row.ci[0]) / 2) }}</span>
            </td>
            <td class="px-3 py-3 text-right" :class="{ 'font-semibold text-brand': isIncompleteCoverage(row) }">{{ fmtCoverage(row.coverage) }}</td>
            <td class="px-3 py-3 text-muted-foreground">
              <span class="block">{{ row.mechanism }}</span>
              <span class="mt-0.5 block text-[11px]">{{ row.tier }} &middot; {{ row.writesWeights ? 'writes weights' : 'no weight write' }}</span>
            </td>
            <td class="px-3 py-3 text-right">
              <button type="button" class="inline-flex items-center gap-1 rounded-md px-2 py-1.5 text-[12px] text-muted-foreground hover:bg-accent hover:text-foreground" :aria-expanded="expandedRows.has(row.id)" @click="toggleExpand(row.id)">
                {{ expandedRows.has(row.id) ? 'Hide' : 'Tracks' }}
                <ChevronUp v-if="expandedRows.has(row.id)" class="size-3" /><ChevronDown v-else class="size-3" />
              </button>
            </td>
          </tr>

          <tr v-if="expandedRows.has(row.id)" class="bg-muted/60">
            <td colspan="8" class="p-4">
              <h5 class="mb-2 font-semibold">{{ row.label }} &middot; Detailed Track Matrix</h5>
              <div class="grid grid-cols-3 gap-x-6 gap-y-1">
                <div v-for="suite in getModelSuiteScores(row.id)" :key="suite.boardId" class="min-w-0 border-t border-border py-2.5">
                  <div class="flex justify-between gap-2 font-medium"><span>{{ suite.boardLabel }}</span><span>{{ fmtPct(suite.value) }}</span></div>
                  <div class="mt-1 flex flex-wrap justify-between gap-1 text-[11px] text-muted-foreground"><span>CI: {{ fmtCi(suite.ci) }}</span><span>Coverage: {{ fmtCoverage(suite.coverage) }}</span></div>
                </div>
              </div>
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
</template>
