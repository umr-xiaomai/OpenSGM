<script setup lang="ts">
import SectionHeader from './SectionHeader.vue';
import { BENCHMARK, PROTOCOL } from '../data/opensgm';

</script>

<template>
  <section id="protocol" class="band-section">
    <SectionHeader index="02" title="Protocol" :description="`Frozen framework: ${BENCHMARK.framework}`" />
    <div class="overflow-hidden rounded-lg border border-border">
      <table data-protocol-table class="w-full border-collapse text-left text-[13px]">
        <thead class="border-b border-border bg-muted text-[12px] text-muted-foreground">
          <tr><th scope="col" class="px-3 py-2.5 sm:w-44 sm:px-4">Component</th><th scope="col" class="px-3 py-2.5 sm:px-4">Frozen value</th></tr>
        </thead>
        <tbody class="divide-y divide-border">
          <tr v-for="row in PROTOCOL" :key="row.name" :data-protocol-name="row.name">
            <th scope="row" class="px-3 py-3 align-top font-semibold sm:px-4">{{ row.name }}</th>
            <td class="px-3 py-3 leading-relaxed text-muted-foreground [overflow-wrap:anywhere] sm:px-4">{{ row.value }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
