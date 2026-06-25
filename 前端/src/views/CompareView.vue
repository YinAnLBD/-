<template>
  <div class="compare-page">
    <div class="section-bar">
      <h2><i class="fas fa-balance-scale" style="color:var(--primary)"></i> 文献对比分析</h2>
      <button class="btn btn-primary btn-sm" @click="runCompare" :disabled="comparePaperIds.length < 2">
        <i class="fas fa-play"></i> 开始对比
      </button>
    </div>

    <div v-if="papers.parsedDocs.length < 2">
      <EmptyState icon="fas fa-info-circle" sub="需要至少两篇已解析论文才能进行对比">
        论文数量不足
      </EmptyState>
    </div>

    <template v-else>
      <p style="margin-bottom:12px;color:var(--text-secondary)">选择 2-3 篇论文进行深度对比分析。</p>

      <div class="doc-list" style="margin-bottom:16px">
        <label v-for="doc in papers.parsedDocs" :key="doc.id" class="compare-item">
          <input type="checkbox" :checked="comparePaperIds.includes(doc.id)" @change="togglePaper(doc.id)" />
          <span class="doc-title">{{ doc.title }}</span>
        </label>
      </div>

      <!-- Loading -->
      <div v-if="compareLoading" class="empty-state">
        <div class="icon"><span class="spinner dark"></span></div>
        <p>正在生成对比结果...</p>
      </div>

      <!-- Results -->
      <div v-else-if="compareResult">
        <!-- AI Analysis -->
        <div v-if="compareResult.ai_analysis" class="compare-card">
          <h5><i class="fas fa-robot"></i> AI 深度对比分析</h5>
          <div class="content">{{ compareResult.ai_analysis }}</div>
        </div>

        <!-- Common Keywords -->
        <div v-if="compareResult.common_keywords?.length" class="keywords-bar">
          <span class="kw-label"><i class="fas fa-tags"></i> 共同关键词：</span>
          <span v-for="kw in compareResult.common_keywords" :key="kw" class="kw-tag">{{ kw }}</span>
        </div>

        <!-- Comparison Table -->
        <div class="table-wrap" v-if="compareResult.comparison_table?.length >= 2">
          <table class="compare-table">
            <thead>
              <tr>
                <th>维度</th>
                <th v-for="(paper,pi) in compareResult.comparison_table" :key="pi">
                  {{ paper.title?.slice(0, 30) }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="dim in (compareResult.dimension_keys || [])" :key="dim.key">
                <td class="dim-label">{{ dim.icon }} {{ dim.label }}</td>
                <td v-for="(paper,pi) in compareResult.comparison_table" :key="pi">
                  {{ paper[dim.key]?.slice(0, 200) || '— 未提及 —' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { usePapersStore } from '@/stores/papers'
import EmptyState from '@/components/common/EmptyState.vue'
import api from '@/api'

const papers = usePapersStore()
const comparePaperIds = ref([])
const compareResult = ref(null)
const compareLoading = ref(false)

onMounted(() => papers.fetchDocuments())

function togglePaper(paperId) {
  const idx = comparePaperIds.value.indexOf(paperId)
  if (idx >= 0) {
    comparePaperIds.value.splice(idx, 1)
  } else if (comparePaperIds.value.length < 3) {
    comparePaperIds.value.push(paperId)
  }
}

async function runCompare() {
  if (comparePaperIds.value.length < 2) return
  compareLoading.value = true
  try {
    const res = await api.post('/compare', { paper_ids: comparePaperIds.value })
    compareResult.value = res.data
  } catch (e) {
    alert('对比失败: ' + (e.response?.data?.detail || ''))
  } finally {
    compareLoading.value = false
  }
}
</script>

<style scoped>
.compare-item {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 14px; border-radius: 10px;
  border: 1px solid var(--border); cursor: pointer;
  margin-bottom: 6px;
}
.compare-item:hover { background: rgba(64,158,255,0.04); }
.compare-card {
  background: rgba(64,158,255,0.04);
  border: 1px solid rgba(64,158,255,0.15);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 16px;
}
.compare-card h5 { font-size: 15px; margin-bottom: 10px; color: var(--primary); }
.compare-card .content { white-space: pre-wrap; line-height: 1.8; font-size: 14px; }
.keywords-bar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 12px 0; }
.kw-label { font-size: 13px; color: var(--text-secondary); font-weight: 600; }
.kw-tag {
  font-size: 12px; padding: 3px 10px; border-radius: 12px;
  background: rgba(64,158,255,0.1); color: var(--primary);
}
.table-wrap { overflow-x: auto; }
.compare-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.compare-table th, .compare-table td {
  border: 1px solid var(--border); padding: 10px 12px; text-align: left; vertical-align: top;
}
.compare-table th { background: rgba(64,158,255,0.06); font-weight: 600; }
.dim-label { font-weight: 600; color: var(--primary); white-space: nowrap; }
</style>
