import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/api'

export const useReaderStore = defineStore('reader', () => {
  // PDF reader state
  const paperId = ref('')
  const currentPage = ref(1)
  const totalPages = ref(0)
  const zoom = ref(1.0)
  const loaded = ref(false)

  // Reader data
  const annotations = ref([])
  const bookmarks = ref([])
  const notes = ref([])
  const figures = ref([])
  const citations = ref([])
  const progress = ref({ percentage: 0, current_page: 1, total_pages: 0 })

  // UI state
  const sideTab = ref('annotations')  // annotations | bookmarks | notes | figures

  async function openPaper(id) {
    paperId.value = id
    loaded.value = false
    try {
      const [annRes, bmRes, noteRes, figRes, progRes] = await Promise.all([
        api.get(`/papers/${id}/annotations`),
        api.get(`/papers/${id}/bookmarks`),
        api.get(`/papers/${id}/learning-notes`),
        api.get(`/figures/${id}`),
        api.get(`/papers/${id}/reading-progress`),
      ])
      annotations.value = annRes.data.annotations || []
      bookmarks.value = bmRes.data.bookmarks || []
      notes.value = noteRes.data.notes || []
      figures.value = figRes.data.figures || []
      progress.value = progRes.data.progress || {}
    } catch (e) {
      console.error('加载阅读器数据失败:', e)
    }
  }

  function closePaper() {
    paperId.value = ''
    loaded.value = false
    annotations.value = []
    bookmarks.value = []
    notes.value = []
  }

  return {
    paperId, currentPage, totalPages, zoom, loaded,
    annotations, bookmarks, notes, figures, citations, progress,
    sideTab,
    openPaper, closePaper,
  }
})
