<template>
  <div class="empty-state">
    <div class="icon" v-if="icon"><i :class="icon"></i></div>
    <p><slot /></p>
    <p class="sub" v-if="$slots.sub"><slot name="sub" /></p>
  </div>
</template>

<script setup>
defineProps({
  icon: { type: String, default: 'fas fa-inbox' },
})
</script>
