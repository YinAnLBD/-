<template>
  <div class="modal-overlay" v-if="visible" @click.self="$emit('close')">
    <div class="modal">
      <button class="modal-close" @click="$emit('close')">&times;</button>
      <h3><i class="fas fa-info-circle"></i> 论文详情</h3>
      <div class="field" v-if="paper.title">
        <label>标题</label>
        <div class="value">{{ paper.title }}</div>
      </div>
      <div class="field" v-if="paper.original_filename">
        <label>文件名</label>
        <div class="value">{{ paper.original_filename }}</div>
      </div>
      <div class="field" v-if="paper.total_pages">
        <label>页数</label>
        <div class="value">{{ paper.total_pages }} 页</div>
      </div>
      <div class="field" v-if="paper.upload_time">
        <label>上传时间</label>
        <div class="value">{{ formatTime(paper.upload_time) }}</div>
      </div>
      <div class="field">
        <label>标签</label>
        <div style="display:flex;gap:8px;align-items:center">
          <input v-model="localTags" placeholder="逗号分隔标签" style="flex:1;padding:8px;border:1px solid #dcdfe6;border-radius:8px" />
          <button class="btn btn-primary btn-sm" @click="saveTags">保存</button>
        </div>
      </div>
      <div class="field">
        <label>备注</label>
        <textarea v-model="localNote" rows="3" style="width:100%;padding:8px;border:1px solid #dcdfe6;border-radius:8px;resize:vertical"></textarea>
        <button class="btn btn-primary btn-sm" style="margin-top:8px" @click="saveNote">保存备注</button>
      </div>
      <div class="field">
        <label>收藏</label>
        <button class="btn btn-sm" :class="paper.favorite ? 'btn-danger' : 'btn-outline'" @click="toggleFavorite">
          <i :class="paper.favorite ? 'fas fa-star' : 'far fa-star'"></i>
          {{ paper.favorite ? '取消收藏' : '加入收藏' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { formatTime } from '@/utils/helpers'

const props = defineProps({
  visible: { type: Boolean, default: false },
  paper: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'update-tags', 'update-note', 'update-favorite'])

const localTags = ref('')
const localNote = ref('')

watch(() => props.paper, (p) => {
  if (p) {
    localTags.value = (p.tags || []).join(', ')
    localNote.value = p.note || ''
  }
}, { immediate: true })

function saveTags() {
  const tags = localTags.value.split(/[,，]/).map(t => t.trim()).filter(Boolean)
  emit('update-tags', props.paper.id, tags)
}
function saveNote() {
  emit('update-note', props.paper.id, localNote.value)
}
function toggleFavorite() {
  emit('update-favorite', props.paper.id, !props.paper.favorite)
}
</script>

<style scoped>
.modal-overlay {
  position: fixed; inset: 0; background: rgba(0,0,0,0.4);
  display: flex; align-items: center; justify-content: center;
  z-index: 100; backdrop-filter: blur(4px);
}
.modal {
  background: white; border-radius: 20px; padding: 32px;
  max-width: 560px; width: 90%; max-height: 80vh; overflow-y: auto;
  box-shadow: 0 20px 40px rgba(0,0,0,0.2);
}
.modal h3 { margin-bottom: 20px; }
.modal .field { margin-bottom: 16px; }
.modal .field label {
  font-weight: 600; font-size: 12px; color: var(--text-secondary);
  display: block; margin-bottom: 4px; text-transform: uppercase; letter-spacing: 0.5px;
}
.modal .field .value {
  font-size: 14px; padding: 10px 14px; background: #f8f9fa;
  border-radius: 10px; line-height: 1.6;
}
.modal-close {
  float: right; background: none; border: none; font-size: 26px;
  cursor: pointer; color: var(--text-secondary); line-height: 1;
}
.modal-close:hover { color: var(--text); }
</style>
