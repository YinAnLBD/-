<template>
  <div class="qa-page">
    <div class="chat-container">
      <!-- Toolbar -->
      <div class="chat-toolbar">
        <select v-model="paperFilter">
          <option value="">全部论文</option>
          <option v-for="doc in papers.parsedDocs" :key="doc.id" :value="doc.id">
            {{ doc.title }}
          </option>
        </select>
        <span class="paper-tip">选择论文可获得更准确的回答</span>
        <button class="btn btn-outline btn-sm" @click="clearChat">
          <i class="fas fa-eraser"></i> 清空对话
        </button>
      </div>

      <!-- Messages -->
      <div class="chat-messages" ref="chatBox">
        <div v-if="messages.length === 0" class="empty-chat">
          <div class="icon"><i class="fas fa-robot"></i></div>
          <p>向AI提问，探索论文内容</p>
          <p class="sub">支持多轮对话 · 意图识别 · 论文对比 · 知识图谱查询</p>
        </div>
        <ChatMessage
          v-for="(msg, i) in messages"
          :key="i"
          :message="msg"
        />
      </div>

      <!-- Input -->
      <ChatInput
        v-model="qaInput"
        :loading="qaLoading"
        @send="askQuestion"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { usePapersStore } from '@/stores/papers'
import ChatMessage from '@/components/chat/ChatMessage.vue'
import ChatInput from '@/components/chat/ChatInput.vue'
import api from '@/api'

const route = useRoute()
const papers = usePapersStore()
const qaInput = ref('')
const qaLoading = ref(false)
const paperFilter = ref('')
const messages = ref([])
const chatBox = ref(null)

onMounted(() => {
  papers.fetchDocuments()
  if (route.query.paperId) {
    paperFilter.value = route.query.paperId
  }
})

watch(() => messages.value.length, async () => {
  await nextTick()
  if (chatBox.value) {
    chatBox.value.scrollTop = chatBox.value.scrollHeight
  }
})

async function askQuestion() {
  const q = qaInput.value.trim()
  if (!q || qaLoading.value) return
  qaInput.value = ''

  messages.value.push({ role: 'user', content: q })

  qaLoading.value = true
  try {
    const res = await api.post('/qa', {
      question: q,
      paper_id: paperFilter.value || null,
    })
    messages.value.push({
      role: 'assistant',
      content: res.data.answer || '无回答',
      intent: res.data.intent,
      sources: res.data.sources,
    })
  } catch (e) {
    messages.value.push({
      role: 'assistant',
      content: '抱歉，回答失败: ' + (e.response?.data?.detail || e.message),
    })
  } finally {
    qaLoading.value = false
  }
}

function clearChat() {
  messages.value = []
}
</script>

<style scoped>
.chat-container {
  display: flex; flex-direction: column;
  height: 520px;
  border: 1px solid var(--border);
  border-radius: 16px;
  overflow: hidden;
  background: rgba(255,255,255,0.5);
}
.chat-toolbar {
  display: flex; gap: 10px; align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(255,255,255,0.6);
}
.chat-toolbar select {
  padding: 8px 12px; border-radius: 8px; border: 1px solid var(--border);
  font-size: 13px; flex: 1; background: white;
}
.chat-toolbar .paper-tip { font-size: 12px; color: var(--text-secondary); margin-left: 4px; }
.chat-messages {
  flex: 1; overflow-y: auto; padding: 20px;
  display: flex; flex-direction: column; gap: 14px;
}
.empty-chat {
  text-align: center; padding: 60px 20px; color: var(--text-secondary); margin: auto;
}
.empty-chat .icon { font-size: 52px; opacity: 0.3; margin-bottom: 12px; }
.empty-chat .sub { font-size: 12px; color: #aaa; margin-top: 4px; }
</style>
