<template>
  <div class="login-page" style="max-width:400px;margin:80px auto">
    <div class="login-card">
      <div class="login-logo"><i class="fas fa-flask"></i></div>
      <h2>科研文献解析系统</h2>
      <p class="subtitle">登录以使用完整功能</p>

      <div class="form-group">
        <label>用户名</label>
        <input v-model="username" type="text" placeholder="请输入用户名" @keyup.enter="handleLogin" />
      </div>
      <div class="form-group">
        <label>密码</label>
        <input v-model="password" type="password" placeholder="请输入密码" @keyup.enter="handleLogin" />
      </div>

      <div v-if="errorMsg" class="msg error">{{ errorMsg }}</div>

      <button class="btn btn-primary" style="width:100%" @click="handleLogin" :disabled="loading">
        <span v-if="loading"><span class="spinner"></span> 登录中...</span>
        <span v-else><i class="fas fa-sign-in-alt"></i> 登录</span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import api from '@/api'

const router = useRouter()
const auth = useAuthStore()

const username = ref('')
const password = ref('')
const loading = ref(false)
const errorMsg = ref('')

async function handleLogin() {
  if (!username.value || !password.value) {
    errorMsg.value = '请输入用户名和密码'
    return
  }
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await api.post('/auth/login', {
      username: username.value,
      password: password.value,
    })
    auth.login(res.data.token, res.data.user)
    router.push('/')
  } catch (e) {
    errorMsg.value = e.response?.data?.detail || '登录失败，请检查后端是否启动'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-card {
  background: white;
  border-radius: 20px;
  padding: 40px;
  box-shadow: var(--shadow);
  text-align: center;
}
.login-logo {
  width: 64px; height: 64px;
  background: linear-gradient(135deg, var(--primary), var(--primary-dark));
  border-radius: 16px; display: flex; align-items: center; justify-content: center;
  font-size: 28px; color: white; margin: 0 auto 16px;
  box-shadow: 0 6px 16px rgba(64,158,255,0.3);
}
.login-card h2 { font-size: 20px; font-weight: 700; }
.login-card .subtitle { font-size: 13px; color: var(--text-secondary); margin: 8px 0 24px; }
.form-group { text-align: left; margin-bottom: 16px; }
.form-group label { display: block; font-size: 12px; font-weight: 600; color: var(--text-secondary); margin-bottom: 4px; text-transform: uppercase; }
.form-group input {
  width: 100%; padding: 10px 14px; border: 1px solid var(--border); border-radius: 10px;
  font-size: 14px; outline: none; transition: border-color 0.2s;
}
.form-group input:focus { border-color: var(--primary); }
</style>
