<template>
  <div class="container">
    <!-- Header -->
    <header class="app-header">
      <div class="header-icon"><i class="fas fa-flask"></i></div>
      <div class="header-text">
        <h1>科研文献智能解析与知识服务系统</h1>
        <p><i class="far fa-file-pdf"></i> v4.0 · 多Agent协作 · MySQL持久化</p>
      </div>
      <div class="header-right" v-if="auth.isLoggedIn">
        <div class="user-badge" :class="auth.user?.role">
          <i class="fas fa-user-circle"></i>
          {{ auth.user?.display_name || auth.user?.username }}
          <span class="user-role">{{ auth.user?.role === 'admin' ? '管理员' : '科研人员' }}</span>
        </div>
        <button class="btn-logout" @click="handleLogout">
          <i class="fas fa-sign-out-alt"></i> 退出
        </button>
      </div>
      <div class="header-right" v-else>
        <router-link to="/login" class="btn btn-primary btn-sm">
          <i class="fas fa-sign-in-alt"></i> 登录
        </router-link>
      </div>
    </header>

    <!-- Tab Navigation -->
    <nav class="tab-nav">
      <router-link
        v-for="tab in visibleTabs"
        :key="tab.key"
        :to="tab.route"
        class="tab-btn"
        :class="{ active: currentTab === tab.key }"
      >
        <i :class="tab.icon"></i> {{ tab.label }}
        <span v-if="tab.key === 'docs'" class="badge">{{ papers.documents.length }}</span>
      </router-link>
    </nav>

    <!-- Content -->
    <main class="tab-content">
      <slot />
    </main>

    <!-- Toast -->
    <Teleport to="body">
      <Toast />
    </Teleport>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { usePapersStore } from '@/stores/papers'
import Toast from '@/components/common/Toast.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const papers = usePapersStore()

// Init auth on load
auth.init()

const currentTab = computed(() => route.meta?.tab || 'docs')

const visibleTabs = computed(() => {
  const tabs = [
    { key: 'docs', label: '文献管理', icon: 'fas fa-book', route: '/' },
    { key: 'qa', label: '智能问答', icon: 'fas fa-comments', route: '/qa' },
    { key: 'report', label: '研读报告', icon: 'fas fa-file-alt', route: '/report' },
    { key: 'compare', label: '文献对比', icon: 'fas fa-balance-scale', route: '/compare' },
    { key: 'graph', label: '知识图谱', icon: 'fas fa-project-diagram', route: '/graph' },
    { key: 'reader', label: '在线阅读', icon: 'fas fa-book-open', route: '/reader' },
  ]
  if (auth.isAdmin) {
    tabs.push({ key: 'admin', label: '系统管理', icon: 'fas fa-cog', route: '/admin' })
  }
  return tabs
})

function handleLogout() {
  auth.logout()
  router.push('/login')
}
</script>

<style scoped>
.app-header {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 32px 40px 24px;
  border-bottom: 1px solid var(--border);
}
.header-icon {
  width: 48px; height: 48px;
  background: linear-gradient(135deg, var(--primary), var(--primary-dark));
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  color: white;
  flex-shrink: 0;
  box-shadow: 0 6px 16px rgba(64,158,255,0.3);
}
.header-text h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.3px; }
.header-text p { font-size: 13px; color: var(--text-secondary); margin-top: 2px; }
.header-right {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 12px;
}

/* User badge */
.user-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border-radius: 20px;
  background: rgba(64,158,255,0.08);
  font-size: 13px;
  font-weight: 600;
  color: var(--primary);
}
.user-badge.admin { background: rgba(230,162,60,0.12); color: #b88230; }
.user-badge .user-role {
  font-size: 10px;
  padding: 1px 8px;
  border-radius: 8px;
  background: rgba(64,158,255,0.15);
  text-transform: uppercase;
}
.user-badge.admin .user-role { background: rgba(230,162,60,0.2); }

.btn-logout {
  padding: 6px 14px;
  border-radius: 10px;
  border: 1px solid rgba(245,108,108,0.3);
  background: white;
  color: var(--danger);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}
.btn-logout:hover { background: rgba(245,108,108,0.06); }

/* Tab nav */
.tab-nav {
  display: flex;
  gap: 0;
  padding: 0 40px;
  border-bottom: 1px solid var(--border);
  background: rgba(255,255,255,0.3);
  overflow-x: auto;
}
.tab-btn {
  padding: 14px 24px;
  font-size: 14px;
  font-weight: 600;
  border: none;
  background: none;
  cursor: pointer;
  color: var(--text-secondary);
  border-bottom: 3px solid transparent;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  gap: 8px;
  text-decoration: none;
  white-space: nowrap;
}
.tab-btn:hover { color: var(--primary); }
.tab-btn.active { color: var(--primary); border-bottom-color: var(--primary); }
.tab-btn .badge {
  background: rgba(64,158,255,0.12);
  color: var(--primary);
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  font-weight: 700;
}

.tab-content { padding: 32px 40px; min-height: 400px; }

@media (max-width: 640px) {
  .app-header { padding: 20px; flex-wrap: wrap; }
  .header-text h1 { font-size: 18px; }
  .tab-nav { padding: 0 12px; }
  .tab-btn { padding: 12px 14px; font-size: 13px; }
  .tab-content { padding: 20px 16px; }
}
</style>
