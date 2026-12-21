<template>
  <span aria-hidden="true">
    <img class="site-logo-light size-full" :src="'./opensgm-logo.svg'" alt="" width="512" height="512" />
    <img class="site-logo-dark size-full" :src="'./opensgm-logo-dark.svg'" alt="" width="512" height="512" />
  </span>
</template>

<style scoped>
.site-logo-dark,
.site-logo-light:where(html.dark *) {
  display: none;
}

.site-logo-dark:where(html.dark *) {
  display: block;
}
</style>
