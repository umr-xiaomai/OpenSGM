<script setup lang="ts">
import { ref } from 'vue';
import { ArrowUpRight, Check, Copy, Github, Terminal } from 'lucide-vue-next';
import SectionHeader from './SectionHeader.vue';
import { BENCHMARK, REPRO } from '../data/opensgm';
import { UPSTREAM_REPO_LABEL, UPSTREAM_REPO_URL } from './links';

const copied = ref(false);

const copyCommand = async () => {
  try {
    await navigator.clipboard.writeText(REPRO.command);
    copied.value = true;
    window.setTimeout(() => {
      copied.value = false;
    }, 1600);
  } catch {
    copied.value = false;
  }
};
</script>

<template>
  <section id="repro" class="band-section">
    <SectionHeader index="04" title="Reproduce" />

    <div class="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div class="min-w-0 overflow-hidden rounded-lg border border-border">
        <div
          class="flex items-center justify-between gap-3 border-b border-border bg-muted px-4 py-2"
        >
          <span class="inline-flex items-center gap-2 text-[12px] text-muted-foreground">
            <Terminal class="size-3.5" />
            bash · {{ BENCHMARK.framework }}
          </span>
          <button
            type="button"
            class="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-background px-2.5 text-[12px] text-muted-foreground hover:text-foreground"
            @click="copyCommand"
          >
            <Check v-if="copied" class="size-3 text-emerald-300" />
            <Copy v-else class="size-3" />
            {{ copied ? 'Copied' : 'Copy' }}
          </button>
        </div>

        <pre
          data-repro-command
          class="overflow-x-auto bg-card px-4 py-4 font-mono text-[13px] leading-relaxed text-foreground"
        ><span class="select-none text-muted-foreground/60">$ </span>{{ REPRO.command }}</pre>

        <p class="border-t border-border px-4 py-2.5 text-[12px] leading-relaxed text-muted-foreground">
          <span class="font-mono text-foreground/80">&lt;id&gt;</span>
          is a model id from the leaderboard (e.g. adhara-srg-1.5b).
        </p>
      </div>

      <a
        :href="UPSTREAM_REPO_URL"
        target="_blank"
        rel="noopener noreferrer"
        data-repro-repo
        class="group flex items-start justify-between gap-3 border-b border-border pb-4 pt-2"
      >
        <span>
          <span class="flex items-center gap-1.5 font-display text-[22px] leading-tight group-hover:underline">
            <Github class="size-4 shrink-0" />
            Evaluation repository
          </span>
          <span class="mt-1 block text-[13px] text-muted-foreground">
            {{ UPSTREAM_REPO_LABEL }}
          </span>
        </span>
        <span class="icon-button"><ArrowUpRight class="size-4" /></span>
      </a>
    </div>
  </section>
</template>

