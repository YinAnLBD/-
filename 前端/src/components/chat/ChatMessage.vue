<template>
  <div class="chat-msg" :class="message.role">
    <div class="chat-avatar">
      <i v-if="message.role === 'user'" class="fas fa-user"></i>
      <i v-else class="fas fa-robot"></i>
    </div>
    <div class="chat-bubble-wrap">
      <span v-if="message.intent" class="intent-tag">{{ message.intent }}</span>
      <div class="chat-bubble">{{ message.content }}</div>
      <div v-if="message.sources?.length" class="chat-sources">
        <details>
          <summary>📚 引用来源 ({{ message.sources.length }})</summary>
          <div v-for="(src, i) in message.sources" :key="i" class="src-item">
            <strong>{{ src.title || '来源' + (i+1) }}</strong>
            <span v-if="src.section"> — {{ src.section }}</span>
          </div>
        </details>
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  message: { type: Object, required: true },
})
</script>

<style scoped>
.chat-msg {
  display: flex; gap: 10px; max-width: 88%; animation: fadeIn 0.3s;
}
.chat-msg.user { align-self: flex-end; flex-direction: row-reverse; }
.chat-msg.assistant { align-self: flex-start; }
.chat-avatar {
  width: 34px; height: 34px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-size: 14px; flex-shrink: 0;
}
.chat-msg.user .chat-avatar { background: var(--primary); color: white; }
.chat-msg.assistant .chat-avatar { background: #e8edf5; color: var(--primary); }
.chat-bubble-wrap { flex: 1; min-width: 0; }
.chat-bubble {
  padding: 12px 16px; border-radius: 14px; font-size: 14px; line-height: 1.7;
}
.chat-msg.user .chat-bubble { background: var(--primary); color: white; border-bottom-right-radius: 4px; }
.chat-msg.assistant .chat-bubble { background: white; border: 1px solid var(--border); border-bottom-left-radius: 4px; }
.intent-tag {
  font-size: 11px; display: inline-block; padding: 1px 8px;
  border-radius: 8px; background: rgba(64,158,255,0.08); color: var(--primary);
  margin-bottom: 6px;
}
.chat-sources {
  font-size: 11px; color: var(--text-secondary); margin-top: 8px; font-style: italic;
  padding-top: 6px; border-top: 1px solid var(--border);
}
.chat-sources summary { cursor: pointer; font-weight: 500; }
.src-item { padding: 4px 0; }
</style>
