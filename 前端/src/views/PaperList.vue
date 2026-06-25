<template>
  <div class="paper-list-page">
    <!-- Upload Zone -->
    <UploadZone
      :msg="uploadMsg"
      :msgType="uploadMsgType"
      @upload="handleUpload"
      @drop="handleDrop"
    />

    <!-- Section Header -->
    <div class="section-bar">
      <h2><i class="fas fa-folder-open" style="color:var(--primary)"></i> 文献列表</h2>
      <div style="display:flex;gap:6px">
        <button class="btn btn-outline btn-sm" @click="rebuildKB">
          <i class="fas fa-database"></i> 重建知识库
        </button>
        <button class="btn btn-outline btn-sm" @click="papers.fetchDocuments()">
          <i class="fas fa-sync-alt"></i> 刷新
        </button>
      </div>
    </div>

    <!-- Paper List -->
    <ul class="doc-list" v-if="papers.documents.length">
      <PaperCard
        v-for="doc in papers.documents"
        :key="doc.id"
        :paper="doc"
        @parse="handleParse"
        @detail="openDetail"
        @qa="goToQA"
        @report="goToReport"
        @delete="handleDelete"
      />
    </ul>
    <EmptyState v-else icon="fas fa-book" sub="上传第一篇论文开始研究">
      暂无文献
    </EmptyState>

    <!-- Detail Modal -->
    <PaperDetailModal
      :visible="detailVisible"
      :paper="detailPaper"
      @close="detailVisible = false"
      @update-tags="handleUpdateTags"
      @update-note="handleUpdateNote"
      @update-favorite="handleUpdateFavorite"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { usePapersStore } from '@/stores/papers'
import UploadZone from '@/components/paper/UploadZone.vue'
import PaperCard from '@/components/paper/PaperCard.vue'
import PaperDetailModal from '@/components/paper/PaperDetailModal.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import api from '@/api'

const router = useRouter()
const papers = usePapersStore()

const uploadMsg = ref('')
const uploadMsgType = ref('')
const detailVisible = ref(false)
const detailPaper = ref({})

onMounted(() => {
  papers.fetchDocuments()
})

// Upload
async function handleUpload(e) {
  const file = e.target.files[0]
  if (!file) return
  await uploadFile(file)
  e.target.value = ''
}

async function handleDrop(e) {
  const file = e.dataTransfer.files[0]
  if (!file) return
  await uploadFile(file)
}

async function uploadFile(file) {
  if (!file.name.endsWith('.pdf')) {
    uploadMsg.value = '仅支持 PDF 格式！'
    uploadMsgType.value = 'error'
    return
  }
  uploadMsg.value = '正在上传...'
  uploadMsgType.value = 'info'
  try {
    await papers.upload(file)
    uploadMsg.value = '上传成功'
    uploadMsgType.value = 'success'
  } catch (e) {
    uploadMsg.value = '上传失败: ' + (e.response?.data?.detail || '请检查后端是否启动')
    uploadMsgType.value = 'error'
  }
}

// Actions
async function handleParse(paperId) {
  try {
    await papers.parsePaper(paperId)
  } catch (e) {
    alert('解析失败: ' + (e.response?.data?.detail || ''))
  }
}

function openDetail(paperId) {
  detailPaper.value = papers.documents.find(d => d.id === paperId) || {}
  detailVisible.value = true
}

function goToQA(paperId) {
  router.push({ path: '/qa', query: { paperId } })
}

function goToReport(paperId) {
  router.push({ path: '/report', query: { paperId } })
}

async function handleDelete(paperId) {
  if (!confirm('确定要删除这篇论文吗？此操作不可恢复！')) return
  await papers.deletePaper(paperId)
}

async function handleUpdateTags(paperId, tags) {
  await papers.updateTags(paperId, tags)
  detailVisible.value = false
}

async function handleUpdateNote(paperId, note) {
  await papers.updateNote(paperId, note)
  detailVisible.value = false
}

async function handleUpdateFavorite(paperId, favorite) {
  await papers.updateFavorite(paperId, favorite)
  detailVisible.value = false
}

async function rebuildKB() {
  try {
    await api.post('/knowledge-base/rebuild')
    alert('知识库重建完成')
  } catch (e) {
    alert('重建失败')
  }
}
</script>

<style scoped>
.doc-list { list-style: none; display: flex; flex-direction: column; gap: 8px; }
</style>
