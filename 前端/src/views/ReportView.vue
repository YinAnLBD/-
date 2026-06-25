<template>
  <div class="report-page">
    <div class="section-bar">
      <h2><i class="fas fa-file-alt" style="color:var(--primary)"></i> 研读报告</h2>
      <select v-model="selectedPaperId" @change="loadReport" style="padding:8px 12px;border-radius:8px;border:1px solid #dcdfe6">
        <option value="">-- 选择已解析论文 --</option>
        <option v-for="doc in papers.parsedDocs" :key="doc.id" :value="doc.id">
          {{ doc.title }}
        </option>
      </select>
    </div>

    <div v-if="reportLoading" class="empty-state">
      <div class="icon"><span class="spinner dark"></span></div>
      <p>正在生成报告...</p>
    </div>

    <!-- Structured Report -->
    <div v-else-if="reportData" class="report-content">
      <!-- 7-dimension extracted info -->
      <ExtractedInfo v-if="reportData.extracted" :data="reportData.extracted" />

      <!-- Generated report -->
      <div v-if="reportData.report_json" class="report-section">
        <h3><i class="fas fa-robot"></i> AI 综合分析</h3>
        <div class="report-text" v-html="renderedReport"></div>
      </div>

      <!-- Export -->
      <div style="margin-top:24px;display:flex;gap:10px">
        <button class="btn btn-outline btn-sm" @click="exportReport('docx')">
          <i class="fas fa-download"></i> 导出 DOCX
        </button>
        <button class="btn btn-outline btn-sm" @click="exportReport('txt')">
          <i class="fas fa-file-alt"></i> 导出 TXT
        </button>
      </div>
    </div>

    <EmptyState v-else icon="fas fa-file-alt" sub="选择一篇已解析的论文，AI将自动生成研读报告">
      请选择论文生成报告
    </EmptyState>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { usePapersStore } from '@/stores/papers'
import ExtractedInfo from '@/components/report/ExtractedInfo.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import api from '@/api'

const route = useRoute()
const papers = usePapersStore()
const selectedPaperId = ref('')
const reportData = ref(null)
const reportLoading = ref(false)

onMounted(() => {
  papers.fetchDocuments()
  if (route.query.paperId) {
    selectedPaperId.value = route.query.paperId
    loadReport()
  }
})

async function loadReport() {
  if (!selectedPaperId.value) return
  reportLoading.value = true
  try {
    const res = await api.get(`/report/${selectedPaperId.value}`)
    reportData.value = res.data
  } catch (e) {
    reportData.value = null
    alert('加载报告失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    reportLoading.value = false
  }
}

const renderedReport = computed(() => {
  const json = reportData.value?.report_json
  if (!json) return ''
  // Simple markdown-like rendering
  return json.content ? json.content.replace(/\n/g, '<br>') : JSON.stringify(json, null, 2)
})

function exportReport(format) {
  window.open(`http://localhost:8000/report/${selectedPaperId.value}/export?format=${format}`, '_blank')
}
</script>

<style scoped>
.report-content {
  background: rgba(255,255,255,0.6);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 24px;
}
.report-section { margin-top: 20px; }
.report-section h3 { font-size: 16px; margin-bottom: 12px; }
.report-text { line-height: 1.8; font-size: 14px; }
</style>
