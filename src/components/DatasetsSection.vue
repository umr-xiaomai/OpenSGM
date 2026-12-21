<script setup lang="ts">
import { ref } from 'vue';
import { ArrowUpRight } from 'lucide-vue-next';
import SectionHeader from './SectionHeader.vue';
import DatasetModal from './DatasetModal.vue';
import { DATASETS } from '../data/opensgm';

const activeDatasetId = ref<string | null>(null);
</script>

<template>
  <section id="datasets" class="band-section">
    <SectionHeader index="03" title="Datasets" />

    <div class="grid grid-cols-1 gap-x-6 sm:grid-cols-2 lg:grid-cols-3">
      <article
        v-for="dataset in DATASETS"
        :key="dataset.id"
        class="group border-b border-border py-4"
      >
        <p class="mb-1.5 text-[12px] font-semibold text-brand">{{ dataset.id }}</p>
        <h3>
          <button type="button" :data-dataset-id="dataset.id" aria-haspopup="dialog" class="flex w-full items-center justify-between gap-3 text-left font-display text-[22px] leading-tight hover:underline" @click="activeDatasetId = dataset.id">
            {{ dataset.name }}
            <span class="icon-button" aria-hidden="true"><ArrowUpRight class="size-4" /></span>
          </button>
        </h3>
        <div class="text-[13px] font-semibold">{{ dataset.n }}</div>
        <p class="mt-1 text-[13px] leading-relaxed text-muted-foreground">{{ dataset.desc }}</p>
      </article>
    </div>

    <!-- Deep-dive technical detail modal -->
    <DatasetModal :dataset-id="activeDatasetId" @close="activeDatasetId = null" />
  </section>
</template>

