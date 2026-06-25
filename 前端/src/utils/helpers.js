/**
 * Format timestamp to readable string
 */
export function formatTime(isoStr) {
  if (!isoStr) return ''
  const d = new Date(isoStr)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/**
 * Format file size in bytes to human-readable
 */
export function formatSize(bytes) {
  if (!bytes) return ''
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

/**
 * Status tag CSS class
 */
export function statusTagClass(status) {
  const map = {
    '待解析': 'pending',
    '解析中': 'parsing',
    '已解析': 'done',
    '解析失败': 'failed',
  }
  return map[status] || 'pending'
}

/**
 * Status icon
 */
export function statusIcon(status) {
  const map = {
    '待解析': 'fas fa-clock',
    '解析中': 'fas fa-spinner fa-pulse',
    '已解析': 'fas fa-check-circle',
    '解析失败': 'fas fa-exclamation-circle',
  }
  return map[status] || 'fas fa-clock'
}

/**
 * Truncate text
 */
export function truncate(text, maxLen = 200) {
  if (!text) return ''
  return text.length > maxLen ? text.slice(0, maxLen) + '...' : text
}

/**
 * Generate a unique ID (short)
 */
export function uid() {
  return Math.random().toString(36).slice(2, 10)
}
