<template>
  <li class="doc-item">
    <div class="doc-left">
      <div class="doc-icon"><i class="fas fa-file-pdf"></i></div>
      <div class="doc-info">
        <div class="doc-title" :title="paper.title">
          <i v-if="paper.favorite" class="fas fa-star" style="color:#e6a23c;margin-right:6px"></i>
          {{ paper.title }}
        </div>
        <div class="doc-meta">
          {{ formatTime(paper.upload_time) }}
          <span v-if="paper.file_size"> | {{ formatSize(paper.file_size) }}</span>
          <span v-if="paper.total_pages"> | {{ paper.total_pages }} 页</span>
        </div>
      </div>
    </div>

    <span class="status-tag" :class="statusTagClass(paper.status)">
      <i :class="statusIcon(paper.status)"></i> {{ paper.status }}
    </span>

    <div class="doc-actions">
      <template v-if="paper.status==='待解析'">
        <button class="btn btn-primary btn-sm" @click="$emit('parse', paper.id)">
          <i class="fas fa-play"></i> 解析
        </button>
      </template>
      <template v-if="paper.status==='已解析'">
        <button class="btn btn-outline btn-sm" @click="$emit('detail', paper.id)">
          <i class="fas fa-eye"></i> 详情
        </button>
        <button class="btn btn-outline btn-sm" @click="$emit('qa', paper.id)">
          <i class="fas fa-question-circle"></i> 问答
        </button>
        <button class="btn btn-outline btn-sm" @click="$emit('report', paper.id)">
          <i class="fas fa-file-alt"></i> 报告
        </button>
      </template>
      <template v-if="paper.status==='解析中'">
        <span class="status-tag processing"><span class="spinner dark"></span> 解析中...</span>
      </template>
      <button class="btn btn-sm" style="background:#f0f0f0;color:#999" @click="$emit('delete', paper.id)">
        <i class="fas fa-trash-alt"></i>
      </button>
    </div>
  </li>
</template>

<script setup>
import { formatTime, formatSize, statusTagClass, statusIcon } from '@/utils/helpers'

defineProps({
  paper: { type: Object, required: true },
})
defineEmits(['parse', 'detail', 'qa', 'report', 'delete'])
</script>

<style scoped>
.doc-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  background: rgba(255,255,255,0.6);
  border-radius: 14px;
  border: 1px solid var(--border);
  transition: all 0.25s;
}
.doc-item:hover { background: white; box-shadow: 0 4px 16px rgba(26,35,50,0.06); transform: translateX(3px); }
.doc-left { display: flex; align-items: center; gap: 12px; flex: 1; min-width: 0; }
.doc-icon {
  width: 36px; height: 36px; border-radius: 10px;
  display: flex; align-items: center; justify-content: center;
  color: white; font-size: 15px; flex-shrink: 0;
  background: linear-gradient(135deg, #f56c6c, #e04040);
  box-shadow: 0 4px 8px rgba(245,108,108,0.2);
}
.doc-info { flex: 1; min-width: 0; }
.doc-title { font-size: 14px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.doc-meta { font-size: 11px; color: var(--text-secondary); margin-top: 2px; }
.doc-actions { display: flex; gap: 6px; flex-shrink: 0; flex-wrap: wrap; }
</style>
