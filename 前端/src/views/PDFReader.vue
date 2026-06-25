<template>
  <div class="reader-page">
    <!-- Paper selector -->
    <div class="reader-toolbar">
      <select v-model="readerPaperId" @change="openReader">
        <option value="">-- 选择已解析的论文 --</option>
        <option v-for="doc in papers.parsedDocs" :key="doc.id" :value="doc.id">
          {{ doc.title }}
        </option>
      </select>

      <template v-if="readerPaperId && readerLoaded">
        <div class="page-nav">
          <button class="btn btn-outline btn-sm" @click="prevPage" :disabled="readerPage <= 1">
            <i class="fas fa-chevron-left"></i>
          </button>
          <input type="number" v-model.number="readerPage" @change="goToPage" :min="1" :max="readerTotalPages" />
          <span>/ {{ readerTotalPages }}</span>
          <button class="btn btn-outline btn-sm" @click="nextPage" :disabled="readerPage >= readerTotalPages">
            <i class="fas fa-chevron-right"></i>
          </button>
        </div>
        <div class="zoom-controls">
          <button class="btn btn-outline btn-sm" @click="zoomOut"><i class="fas fa-search-minus"></i></button>
          <span>{{ Math.round(readerZoom * 100) }}%</span>
          <button class="btn btn-outline btn-sm" @click="zoomIn"><i class="fas fa-search-plus"></i></button>
        </div>
      </template>
    </div>

    <div v-if="!readerPaperId" class="empty-state">
      <div class="icon"><i class="fas fa-book-open"></i></div>
      <p>选择一篇已解析的论文开始阅读</p>
    </div>

    <!-- Reader Layout -->
    <div v-else class="reader-layout">
      <!-- Left Sidebar -->
      <div class="reader-sidebar">
        <div class="sidebar-section">
          <h4><i class="fas fa-list"></i> 导航</h4>
          <div class="sidebar-tabs">
            <button :class="{active: sideTab==='annotations'}" @click="sideTab='annotations'">标注</button>
            <button :class="{active: sideTab==='bookmarks'}" @click="sideTab='bookmarks'">书签</button>
            <button :class="{active: sideTab==='notes'}" @click="sideTab='notes'">笔记</button>
            <button :class="{active: sideTab==='figures'}" @click="sideTab='figures'">图表</button>
          </div>
        </div>

        <!-- Annotations -->
        <div v-if="sideTab==='annotations'" class="sidebar-content">
          <div class="empty-mini" v-if="!annotations.length">
            <div class="icon"><i class="fas fa-highlighter"></i></div>
            <span>暂无标注</span>
          </div>
          <div v-for="ann in annotations" :key="ann.id" class="sidebar-item" @click="goToPage(ann.page_num)">
            <span class="item-icon" :style="{color: ann.color}"><i class="fas fa-highlighter"></i></span>
            <span class="item-text">{{ ann.highlight || ann.text || '(空)' }}</span>
            <span class="item-page">p.{{ ann.page_num }}</span>
            <span class="item-del" @click.stop="deleteAnnotation(ann.id)"><i class="fas fa-times"></i></span>
          </div>
        </div>

        <!-- Bookmarks -->
        <div v-if="sideTab==='bookmarks'" class="sidebar-content">
          <div class="empty-mini" v-if="!bookmarks.length">
            <div class="icon"><i class="fas fa-bookmark"></i></div>
            <span>暂无书签</span>
          </div>
          <div v-for="bm in bookmarks" :key="bm.id" class="sidebar-item" @click="goToPage(bm.page_num)">
            <span class="item-icon"><i class="fas fa-bookmark" style="color:var(--primary)"></i></span>
            <span class="item-text">{{ bm.title }}</span>
            <span class="item-page">p.{{ bm.page_num }}</span>
            <span class="item-del" @click.stop="deleteBookmark(bm.id)"><i class="fas fa-times"></i></span>
          </div>
        </div>

        <!-- Notes -->
        <div v-if="sideTab==='notes'" class="sidebar-content">
          <div class="note-card" v-for="note in notes" :key="note.id">
            <div class="note-header">
              <span>p.{{ note.page_num }}</span>
              <span>{{ note.created_at?.slice(0,10) }}</span>
            </div>
            <div class="note-content">{{ note.content }}</div>
            <div class="note-tags">
              <span v-for="tag in (note.tags || [])" :key="tag" class="note-tag">{{ tag }}</span>
            </div>
          </div>
        </div>

        <!-- Figures -->
        <div v-if="sideTab==='figures'" class="sidebar-content">
          <div class="empty-mini" v-if="!figures.length">
            <span>暂无图表</span>
          </div>
          <div v-for="fig in figures" :key="fig.id" class="sidebar-item">
            <span class="item-icon"><i class="fas fa-chart-bar"></i></span>
            <span class="item-text">{{ fig.caption || `图表 ${fig.number}` }}</span>
          </div>
        </div>
      </div>

      <!-- Center: PDF Canvas -->
      <div class="reader-center" ref="readerCenter">
        <div v-if="!readerLoaded" class="empty-state">
          <div class="icon"><span class="spinner dark"></span></div>
          <p>正在加载 PDF...</p>
        </div>
        <canvas ref="pdfCanvasRef" id="pdf-canvas"></canvas>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { usePapersStore } from '@/stores/papers'
import api from '@/api'

const papers = usePapersStore()
const readerPaperId = ref('')
const readerLoaded = ref(false)
const readerPage = ref(1)
const readerTotalPages = ref(0)
const readerZoom = ref(1.0)
const sideTab = ref('annotations')

const annotations = ref([])
const bookmarks = ref([])
const notes = ref([])
const figures = ref([])

const readerCenter = ref(null)
const pdfCanvasRef = ref(null)
let pdfDocInstance = null

onMounted(() => papers.fetchDocuments())

async function openReader() {
  if (!readerPaperId.value) return
  readerLoaded.value = false

  // Load reader data
  try {
    const [annRes, bmRes, noteRes, figRes] = await Promise.all([
      api.get(`/papers/${readerPaperId.value}/annotations`),
      api.get(`/papers/${readerPaperId.value}/bookmarks`),
      api.get(`/papers/${readerPaperId.value}/learning-notes`),
      api.get(`/figures/${readerPaperId.value}`),
    ])
    annotations.value = annRes.data.annotations || []
    bookmarks.value = bmRes.data.bookmarks || []
    notes.value = noteRes.data.notes || []
    figures.value = figRes.data.figures || []
  } catch (e) {
    console.error('加载阅读数据失败:', e)
  }

  // Load PDF via pdfjs-dist
  const pdfjsLib = await import('pdfjs-dist')
  pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://unpkg.com/pdfjs-dist@3/build/pdf.worker.min.js'

  const pdfUrl = `http://localhost:8000/papers/${readerPaperId.value}/pdf`
  try {
    pdfDocInstance = await pdfjsLib.getDocument(pdfUrl).promise
    readerTotalPages.value = pdfDocInstance.numPages
    readerPage.value = 1
    readerLoaded.value = true
    await renderPage()
  } catch (e) {
    console.error('加载PDF失败:', e)
  }
}

async function renderPage() {
  if (!pdfDocInstance || !pdfCanvasRef.value) return
  const page = await pdfDocInstance.getPage(readerPage.value)
  const viewport = page.getViewport({ scale: readerZoom.value * 1.5 })
  const canvas = pdfCanvasRef.value
  canvas.width = viewport.width
  canvas.height = viewport.height
  const ctx = canvas.getContext('2d')
  await page.render({ canvasContext: ctx, viewport }).promise
}

async function nextPage() { if (readerPage.value < readerTotalPages.value) { readerPage.value++; await renderPage(); } }
async function prevPage() { if (readerPage.value > 1) { readerPage.value--; await renderPage(); } }
async function goToPage() {
  readerPage.value = Math.max(1, Math.min(readerPage.value, readerTotalPages.value))
  await renderPage()
}
async function zoomIn() { readerZoom.value = Math.min(3.0, readerZoom.value + 0.25); await renderPage() }
async function zoomOut() { readerZoom.value = Math.max(0.5, readerZoom.value - 0.25); await renderPage() }

async function deleteAnnotation(id) {
  await api.delete(`/papers/${readerPaperId.value}/annotations/${id}`)
  annotations.value = annotations.value.filter(a => a.id !== id)
}
async function deleteBookmark(id) {
  await api.delete(`/papers/${readerPaperId.value}/bookmarks/${id}`)
  bookmarks.value = bookmarks.value.filter(b => b.id !== id)
}
</script>

<style scoped>
.reader-toolbar {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 16px;
  background: rgba(255,255,255,0.6);
  border-bottom: 1px solid var(--border);
  flex-wrap: wrap;
}
.reader-toolbar select { padding: 6px 12px; border-radius: 8px; border: 1px solid #dcdfe6; font-size: 13px; max-width: 260px; }
.page-nav { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.page-nav input { width: 48px; text-align: center; padding: 5px; border: 1px solid #dcdfe6; border-radius: 6px; font-size: 13px; }
.zoom-controls { display: flex; align-items: center; gap: 4px; font-size: 12px; }
.reader-layout { display: flex; gap: 0; height: calc(100vh - 260px); min-height: 600px; }
.reader-sidebar {
  width: 260px; flex-shrink: 0; overflow-y: auto;
  background: rgba(248,250,252,0.7); border-right: 1px solid var(--border);
  padding: 12px; display: flex; flex-direction: column; gap: 12px;
}
.reader-center {
  flex: 1; overflow: auto; background: #525659;
  display: flex; align-items: flex-start; justify-content: center;
  padding: 16px;
}
#pdf-canvas { box-shadow: 0 4px 24px rgba(0,0,0,0.3); max-width: 100%; }
.sidebar-section h4 { font-size: 12px; font-weight: 700; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 8px; }
.sidebar-tabs { display: flex; gap: 4px; margin-bottom: 8px; }
.sidebar-tabs button {
  flex: 1; padding: 4px 8px; font-size: 11px; border: 1px solid var(--border);
  border-radius: 6px; background: white; cursor: pointer;
}
.sidebar-tabs button.active { background: var(--primary); color: white; border-color: var(--primary); }
.sidebar-item {
  padding: 8px 10px; border-radius: 8px; cursor: pointer; font-size: 12px;
  transition: all 0.15s; display: flex; align-items: flex-start; gap: 8px;
  border: 1px solid transparent; margin-bottom: 4px;
}
.sidebar-item:hover { background: rgba(64,158,255,0.06); border-color: rgba(64,158,255,0.15); }
.sidebar-item .item-page { font-size: 10px; color: var(--primary); white-space: nowrap; }
.sidebar-item .item-del { opacity: 0; transition: opacity 0.15s; color: var(--danger); cursor: pointer; }
.sidebar-item:hover .item-del { opacity: 0.7; }
.empty-mini { text-align: center; padding: 20px 8px; color: #bbb; font-size: 12px; }
.note-card { background: white; border: 1px solid var(--border); border-radius: 8px; padding: 10px; margin-bottom: 8px; font-size: 12px; }
.note-card .note-header { display: flex; justify-content: space-between; margin-bottom: 4px; color: var(--text-secondary); font-size: 11px; }
.note-card .note-content { line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.note-card .note-tags { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 6px; }
.note-tag { font-size: 10px; padding: 2px 8px; border-radius: 10px; background: rgba(64,158,255,0.1); color: var(--primary); }
</style>
