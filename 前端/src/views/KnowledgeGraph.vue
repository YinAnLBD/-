<template>
  <div class="graph-page">
    <div class="section-bar">
      <h2><i class="fas fa-project-diagram" style="color:var(--primary)"></i> 学术知识图谱</h2>
      <div style="display:flex;gap:6px">
        <button class="btn btn-outline btn-sm" @click="loadGraph">
          <i class="fas fa-sync-alt"></i> 刷新
        </button>
        <button class="btn btn-outline btn-sm" @click="rebuildGraph">
          <i class="fas fa-database"></i> 重建图谱
        </button>
      </div>
    </div>

    <div v-if="graphLoading" class="empty-state">
      <div class="icon"><span class="spinner dark"></span></div>
      <p>正在加载知识图谱...</p>
    </div>

    <div v-else-if="graphData && graphData.nodes?.length">
      <!-- Legend -->
      <div style="display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:var(--text-secondary);margin-bottom:12px">
        <span><i class="fas fa-circle" style="color:#5470c6"></i> 论文</span>
        <span><i class="fas fa-circle" style="color:#91cc75"></i> 方法</span>
        <span><i class="fas fa-circle" style="color:#fac858"></i> 数据集</span>
        <span><i class="fas fa-circle" style="color:#ee6666"></i> 指标</span>
        <span><i class="fas fa-circle" style="color:#73c0de"></i> 领域</span>
        <span>节点: {{ graphData.stats?.total_nodes || graphData.nodes.length }}</span>
        <span>边: {{ graphData.stats?.total_edges || graphData.edges?.length || 0 }}</span>
      </div>

      <!-- ECharts Canvas -->
      <div ref="graphChart" style="width:100%;height:500px;border:1px solid var(--border);border-radius:16px;background:white"></div>
    </div>

    <EmptyState v-else icon="fas fa-project-diagram" sub="上传并解析论文后，系统会自动抽取实体与关系构建图谱">
      暂无知识图谱数据
    </EmptyState>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch } from 'vue'
import EmptyState from '@/components/common/EmptyState.vue'
import api from '@/api'
import * as echarts from 'echarts'

const graphData = ref(null)
const graphLoading = ref(false)
const graphChart = ref(null)
let chartInstance = null

onMounted(() => loadGraph())
onUnmounted(() => {
  if (chartInstance) chartInstance.dispose()
})

async function loadGraph() {
  graphLoading.value = true
  try {
    const res = await api.get('/graph')
    graphData.value = res.data
    renderGraph()
  } catch (e) {
    console.error('加载图谱失败:', e)
  } finally {
    graphLoading.value = false
  }
}

async function rebuildGraph() {
  if (!confirm('确认重建知识图谱？')) return
  try {
    await api.post('/graph/rebuild')
    await loadGraph()
  } catch (e) {
    alert('重建失败')
  }
}

function renderGraph() {
  if (!graphData.value || !graphChart.value) return
  if (chartInstance) chartInstance.dispose()
  chartInstance = echarts.init(graphChart.value)

  const data = graphData.value
  const categories = [
    { name: '论文' },
    { name: '方法' },
    { name: '数据集' },
    { name: '指标' },
    { name: '领域' },
  ]

  const typeMap = { paper: 0, method: 1, dataset: 2, metric: 3, field: 4 }

  const nodes = data.nodes.map(n => ({
    id: n.id,
    name: n.name || n.id,
    category: typeMap[n.type] || 0,
    symbolSize: n.count ? Math.min(20 + n.count * 5, 50) : 25,
  }))

  const edges = (data.edges || []).map(e => ({
    source: e.source,
    target: e.target,
    label: { show: true, formatter: e.label || e.relation_type, fontSize: 9 },
    lineStyle: { opacity: 0.5, curveness: 0.2 },
  }))

  chartInstance.setOption({
    tooltip: {
      formatter: (params) => {
        if (params.dataType === 'node') {
          return `<b>${params.data.name}</b><br/>类型: ${categories[params.data.category]?.name || '未知'}`
        }
        return `${params.data.source} → ${params.data.target}`
      },
    },
    legend: [{ data: categories.map(c => c.name), bottom: 0 }],
    series: [{
      type: 'graph',
      layout: 'force',
      roam: true,
      draggable: true,
      categories,
      force: { repulsion: 300, edgeLength: [100, 250], gravity: 0.1 },
      data: nodes,
      edges,
      emphasis: { focus: 'adjacency', lineStyle: { width: 3 } },
    }],
  })
}

watch(graphData, () => renderGraph())
</script>
