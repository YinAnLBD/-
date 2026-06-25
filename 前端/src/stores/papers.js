import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/api'

export const usePapersStore = defineStore('papers', () => {
  const documents = ref([])
  const loading = ref(false)

  const parsedDocs = computed(() =>
    documents.value.filter(d => d.status === '已解析')
  )

  async function fetchDocuments() {
    loading.value = true
    try {
      const res = await api.get('/documents')
      documents.value = res.data
    } catch (e) {
      console.error('获取文献列表失败:', e)
    } finally {
      loading.value = false
    }
  }

  async function upload(file) {
    const fd = new FormData()
    fd.append('file', file)
    const res = await api.post('/upload', fd)
    await fetchDocuments()
    return res.data
  }

  async function parsePaper(paperId) {
    await api.post(`/parse/${paperId}`)
    await fetchDocuments()
  }

  async function deletePaper(paperId) {
    await api.delete(`/documents/${paperId}`)
    await fetchDocuments()
  }

  async function updateTags(paperId, tags) {
    await api.put(`/documents/${paperId}/tags`, { tags })
    await fetchDocuments()
  }

  async function updateFavorite(paperId, favorite) {
    await api.put(`/documents/${paperId}/favorite`, { favorite })
    await fetchDocuments()
  }

  async function updateNote(paperId, note) {
    await api.put(`/documents/${paperId}/note`, { note })
    await fetchDocuments()
  }

  return {
    documents, loading, parsedDocs,
    fetchDocuments, upload, parsePaper, deletePaper,
    updateTags, updateFavorite, updateNote,
  }
})
