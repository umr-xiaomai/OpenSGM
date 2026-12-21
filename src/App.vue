<script setup lang="ts">
import { onMounted } from 'vue';
import Header from './components/Header.vue';
import Hero from './components/Hero.vue';
import LeaderboardSection from './components/LeaderboardSection.vue';
import BenchmarkBrief from './components/BenchmarkBrief.vue';
import ProtocolSection from './components/ProtocolSection.vue';
import DatasetsSection from './components/DatasetsSection.vue';
import ReproSection from './components/ReproSection.vue';
import Footer from './components/Footer.vue';
import { useTheme } from './composables/useTheme';

defineProps<{ initialBoardId: string }>();

const { initTheme } = useTheme();

onMounted(() => {
  initTheme();
});
</script>

<template>
  <div class="flex min-h-screen flex-col bg-background text-foreground">
    <a href="#leaderboard" class="skip-link">Skip to leaderboard</a>
    <Header />

    <main class="site-container content-layout flex-1">
      <Hero class="content-intro" />
      <LeaderboardSection :initial-board-id="initialBoardId" class="content-board" />
      <BenchmarkBrief class="content-brief" />
      <div class="reference-sections">
        <ProtocolSection />
        <DatasetsSection />
        <ReproSection />
      </div>
    </main>

    <Footer />
  </div>
</template>
