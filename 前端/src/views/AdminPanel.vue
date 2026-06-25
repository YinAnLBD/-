<template>
  <div class="admin-page">
    <div class="section-bar">
      <h2><i class="fas fa-cog" style="color:var(--warning)"></i> 系统管理</h2>
    </div>

    <!-- User Management -->
    <div class="admin-section">
      <h3><i class="fas fa-users"></i> 用户管理</h3>

      <!-- Create user -->
      <div class="admin-form">
        <input v-model="newUser.username" placeholder="用户名" />
        <input v-model="newUser.password" type="password" placeholder="密码" />
        <select v-model="newUser.role">
          <option value="researcher">科研人员</option>
          <option value="admin">管理员</option>
        </select>
        <input v-model="newUser.display_name" placeholder="显示名称" />
        <input v-model="newUser.email" placeholder="邮箱" />
        <button class="btn btn-primary btn-sm" @click="createUser">
          <i class="fas fa-plus"></i> 创建用户
        </button>
      </div>

      <div v-if="adminMsg" class="msg" :class="adminMsgType">{{ adminMsg }}</div>

      <!-- User list -->
      <table class="admin-table" v-if="adminUsers.length">
        <thead>
          <tr>
            <th>ID</th>
            <th>用户名</th>
            <th>显示名称</th>
            <th>角色</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="user in adminUsers" :key="user.id">
            <td>{{ user.id }}</td>
            <td>{{ user.username }}</td>
            <td>{{ user.display_name }}</td>
            <td>{{ user.role }}</td>
            <td>{{ user.is_active ? '激活' : '禁用' }}</td>
            <td>
              <button class="btn btn-outline btn-sm" @click="editUser(user)"><i class="fas fa-edit"></i></button>
              <button class="btn btn-sm btn-danger" @click="deleteUser(user)"><i class="fas fa-trash"></i></button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Data Export -->
    <div class="admin-section">
      <h3><i class="fas fa-download"></i> 数据导出</h3>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <input v-model="exportPaperId" placeholder="论文ID（留空=全部）" style="padding:8px;border:1px solid #dcdfe6;border-radius:8px" />
        <select v-model="exportFormat" style="padding:8px;border:1px solid #dcdfe6;border-radius:8px">
          <option value="json">JSON</option>
          <option value="csv">CSV</option>
        </select>
        <button class="btn btn-primary btn-sm" @click="exportData">
          <i class="fas fa-download"></i> 导出
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import api from '@/api'

const adminUsers = ref([])
const adminMsg = ref('')
const adminMsgType = ref('info')
const newUser = reactive({ username: '', password: '', role: 'researcher', display_name: '', email: '' })
const exportPaperId = ref('')
const exportFormat = ref('json')

onMounted(() => fetchUsers())

async function fetchUsers() {
  try {
    const res = await api.get('/admin/users')
    adminUsers.value = res.data.users || []
  } catch (e) { /* noop */ }
}

async function createUser() {
  if (!newUser.username || !newUser.password) {
    adminMsg.value = '用户名和密码不能为空'; adminMsgType.value = 'error'; return
  }
  if (newUser.password.length < 6) {
    adminMsg.value = '密码长度不能少于6位'; adminMsgType.value = 'error'; return
  }
  try {
    const res = await api.post('/auth/register', { ...newUser })
    adminMsg.value = res.data.message || '创建成功'
    adminMsgType.value = 'success'
    newUser.username = ''; newUser.password = ''; newUser.display_name = ''; newUser.email = ''
    await fetchUsers()
  } catch (e) {
    adminMsg.value = e.response?.data?.detail || '创建失败'
    adminMsgType.value = 'error'
  }
}

async function editUser(user) {
  // Simple inline edit - in production use a modal
  const role = prompt('角色 (researcher/admin):', user.role)
  if (role) {
    try {
      await api.put(`/admin/users/${user.id}`, { role })
      await fetchUsers()
    } catch (e) { alert('更新失败') }
  }
}

async function deleteUser(user) {
  if (!confirm(`确定删除用户 "${user.username}" 吗？`)) return
  try {
    await api.delete(`/admin/users/${user.id}`)
    await fetchUsers()
  } catch (e) { alert('删除失败: ' + (e.response?.data?.detail || '')) }
}

async function exportData() {
  try {
    const params = { format: exportFormat.value }
    if (exportPaperId.value) params.paper_id = exportPaperId.value
    const res = await api.get('/admin/data/export', { params })
    if (exportFormat.value === 'csv') {
      const blob = new Blob([res.data], { type: 'text/csv' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a'); a.href = url; a.download = 'research_data_export.csv'
      a.click(); URL.revokeObjectURL(url)
    } else {
      alert('导出成功，请在控制台查看')
      console.log(res.data)
    }
  } catch (e) { alert('导出失败') }
}
</script>

<style scoped>
.admin-section {
  margin-bottom: 32px;
  padding: 20px;
  background: rgba(255,255,255,0.5);
  border: 1px solid var(--border);
  border-radius: 16px;
}
.admin-section h3 { font-size: 16px; margin-bottom: 16px; }
.admin-form {
  display: flex; gap: 10px; flex-wrap: wrap; align-items: center;
  margin-bottom: 12px;
}
.admin-form input, .admin-form select {
  padding: 8px 12px; border: 1px solid #dcdfe6; border-radius: 8px; font-size: 13px;
}
.admin-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.admin-table th, .admin-table td {
  border: 1px solid var(--border); padding: 8px 12px; text-align: left;
}
.admin-table th { background: rgba(0,0,0,0.03); font-weight: 600; }
</style>
