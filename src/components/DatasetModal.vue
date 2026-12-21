<script setup lang="ts">
import { computed, ref } from 'vue';
import { ArrowUpRight, Check, Copy } from 'lucide-vue-next';
import { DATASET_DETAILS, type DatasetDetail } from '../data/datasetDetails';
import { UPSTREAM_REPO_LABEL, UPSTREAM_REPO_URL } from './links';
import ModalShell from './ModalShell.vue';

const props = defineProps<{
  datasetId: string | null;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
}>();

const detail = computed<DatasetDetail | null>(() =>
  props.datasetId ? DATASET_DETAILS[props.datasetId] ?? null : null
);

const copiedCommand = ref(false);
const copiedSample = ref(false);

const formattedJson = computed(() => {
  if (!detail.value) return '';
  return JSON.stringify(detail.value.sampleData, null, 2);
});

const copyCommand = async () => {
  if (!detail.value) return;
  try {
    await navigator.clipboard.writeText(detail.value.cliCommand);
    copiedCommand.value = true;
    window.setTimeout(() => {
      copiedCommand.value = false;
    }, 1600);
  } catch {
    copiedCommand.value = false;
  }
};

const copySample = async () => {
  if (!formattedJson.value) return;
  try {
    await navigator.clipboard.writeText(formattedJson.value);
    copiedSample.value = true;
    window.setTimeout(() => {
      copiedSample.value = false;
    }, 1600);
  } catch {
    copiedSample.value = false;
  }
};

</script>

<template>
  <ModalShell :open="!!detail" :title="detail?.name ?? 'Dataset details'" @close="emit('close')">
    <template v-if="detail" #subtitle>
      {{ detail.id }} &middot; {{ detail.subtitle }} &middot; {{ detail.n }}
    </template>
    <template v-if="detail" #default>
        <div class="min-h-0 space-y-5 overflow-y-auto px-4 py-4 sm:px-5">
          <!-- 1. Key Specs (clean horizontal grid, no nested card boxes) -->
          <div class="grid grid-cols-1 gap-3 border-b border-border/80 pb-4 text-xs sm:grid-cols-3">
            <div>
              <span class="text-[12px] font-semibold text-brand">Task format</span>
              <div class="mt-1 font-medium text-foreground">{{ detail.taskFormat }}</div>
            </div>
            <div>
              <span class="text-[12px] font-semibold text-brand">Target models</span>
              <div class="mt-1 font-medium text-foreground">{{ detail.targetModels }}</div>
            </div>
            <div>
              <span class="text-[12px] font-semibold text-brand">Associated boards</span>
              <div class="mt-1 font-mono text-[11px] text-foreground">{{ detail.boards.join(' · ') }}</div>
            </div>
          </div>

          <!-- 2. Capabilities & Protocol -->
          <div class="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <div>
              <h3 class="text-[13px] font-semibold">
                Evaluated Capabilities
              </h3>
              <ul class="mt-2 space-y-1.5 text-xs text-foreground/90">
                <li
                  v-for="(cap, i) in detail.capabilities"
                  :key="i"
                  class="flex items-start gap-2"
                >
                  <span class="mt-1.5 size-1 shrink-0 rounded-full bg-foreground/40" />
                  <span>{{ cap }}</span>
                </li>
              </ul>
            </div>

            <div>
              <h3 class="text-[13px] font-semibold">
                Protocol & Rules
              </h3>
              <ul class="mt-2 space-y-1.5 text-xs text-muted-foreground">
                <li
                  v-for="(rule, i) in detail.protocolNotes"
                  :key="i"
                  class="flex items-start gap-2"
                >
                  <span class="mt-1.5 size-1 shrink-0 rounded-full bg-muted-foreground/40" />
                  <span>{{ rule }}</span>
                </li>
              </ul>
            </div>
          </div>

          <!-- 3. Sample Data Preview -->
          <div>
            <div class="flex items-center justify-between gap-2 pb-1.5">
              <span class="text-[13px] font-semibold">
                Sample JSON
              </span>
              <button
                type="button"
                class="inline-flex h-8 items-center gap-1.5 rounded-md border border-border px-2 text-[12px] text-muted-foreground hover:bg-muted hover:text-foreground"
                @click="copySample"
              >
                <Check v-if="copiedSample" class="size-3 text-emerald-500" />
                <Copy v-else class="size-3" />
                <span>{{ copiedSample ? 'Copied' : 'Copy' }}</span>
              </button>
            </div>
            <pre
              class="max-h-48 overflow-auto rounded-md border border-border bg-muted p-3 font-mono text-[12px] leading-relaxed"
            >{{ formattedJson }}</pre>
          </div>

          <!-- 4. Reproduction CLI Command -->
          <div>
            <div class="flex items-center justify-between gap-2 pb-1.5">
              <span class="text-[13px] font-semibold">
                CLI Command
              </span>
              <button
                type="button"
                class="inline-flex h-8 items-center gap-1.5 rounded-md border border-border px-2 text-[12px] text-muted-foreground hover:bg-muted hover:text-foreground"
                @click="copyCommand"
              >
                <Check v-if="copiedCommand" class="size-3 text-emerald-500" />
                <Copy v-else class="size-3" />
                <span>{{ copiedCommand ? 'Copied' : 'Copy' }}</span>
              </button>
            </div>
            <pre
              class="overflow-x-auto rounded-md border border-border bg-muted px-3 py-2.5 font-mono text-[12px] leading-relaxed"
            ><code>{{ detail.cliCommand }}</code></pre>
          </div>
        </div>

        <!-- Modal Footer -->
        <div class="flex shrink-0 items-center justify-between gap-3 border-t border-border px-4 py-3 sm:px-5">
          <a
            :href="UPSTREAM_REPO_URL"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1.5 text-[12px] text-muted-foreground hover:text-foreground hover:underline"
          >
            <span>View dataset in {{ UPSTREAM_REPO_LABEL }}</span>
            <ArrowUpRight class="size-3 shrink-0" />
          </a>

          <button
            type="button"
            class="h-8 rounded-md border border-border px-3 text-[12px] hover:bg-muted"
            @click="emit('close')"
          >
            Close
          </button>
        </div>
    </template>
  </ModalShell>
</template>
