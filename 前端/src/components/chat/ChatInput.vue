<template>
  <div class="chat-input-area">
    <input
      :value="modelValue"
      @input="$emit('update:modelValue', $event.target.value)"
      @keyup.enter="$emit('send')"
      placeholder="输入你的问题..."
      :disabled="loading"
    />
    <button class="btn btn-primary" @click="$emit('send')" :disabled="loading || !modelValue">
      <span v-if="loading"><span class="spinner"></span></span>
      <i v-else class="fas fa-paper-plane"></i>
    </button>
  </div>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})
defineEmits(['update:modelValue', 'send'])
</script>

<style scoped>
.chat-input-area {
  display: flex; gap: 10px;
  padding: 14px 16px;
  border-top: 1px solid var(--border);
  background: rgba(255,255,255,0.6);
}
.chat-input-area input {
  flex: 1; padding: 10px 16px; border-radius: 12px;
  border: 1px solid var(--border); font-size: 14px;
  outline: none; transition: border-color 0.2s;
}
.chat-input-area input:focus { border-color: var(--primary); }
</style>
