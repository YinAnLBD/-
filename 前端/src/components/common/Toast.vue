<template>
  <Teleport to="body">
    <div v-if="visible" class="toast" :class="type">
      <i :class="iconClass"></i> {{ message }}
    </div>
  </Teleport>
</template>

<script setup>
import { ref, computed } from 'vue'

const visible = ref(false)
const message = ref('')
const type = ref('success')
let timer = null

const iconClass = computed(() => {
  const icons = { success: 'fas fa-check-circle', error: 'fas fa-exclamation-circle', info: 'fas fa-info-circle' }
  return icons[type.value] || 'fas fa-info-circle'
})

function show(msg, msgType = 'success') {
  message.value = msg
  type.value = msgType
  visible.value = true
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => { visible.value = false }, 3000)
}

defineExpose({ show, success: (m) => show(m, 'success'), error: (m) => show(m, 'error'), info: (m) => show(m, 'info') })
</script>

<style scoped>
.toast {
  position: fixed;
  bottom: 30px;
  left: 50%;
  transform: translateX(-50%);
  padding: 12px 24px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 500;
  z-index: 200;
  animation: fadeIn 0.3s;
  box-shadow: 0 8px 24px rgba(0,0,0,0.12);
}
.toast.success { background: var(--success, #67c23a); color: white; }
.toast.error { background: var(--danger, #f56c6c); color: white; }
.toast.info { background: var(--primary, #409EFF); color: white; }
@keyframes fadeIn {
  from { opacity: 0; transform: translateX(-50%) translateY(10px); }
  to { opacity: 1; transform: translateX(-50%) translateY(0); }
}
</style>
