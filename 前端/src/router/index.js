import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'PaperList',
    component: () => import('@/views/PaperList.vue'),
    meta: { tab: 'docs', title: '文献管理' },
  },
  {
    path: '/qa',
    name: 'QAPanel',
    component: () => import('@/views/QAPanel.vue'),
    meta: { tab: 'qa', title: '智能问答' },
  },
  {
    path: '/report',
    name: 'ReportView',
    component: () => import('@/views/ReportView.vue'),
    meta: { tab: 'report', title: '研读报告' },
  },
  {
    path: '/compare',
    name: 'CompareView',
    component: () => import('@/views/CompareView.vue'),
    meta: { tab: 'compare', title: '文献对比' },
  },
  {
    path: '/graph',
    name: 'KnowledgeGraph',
    component: () => import('@/views/KnowledgeGraph.vue'),
    meta: { tab: 'graph', title: '知识图谱' },
  },
  {
    path: '/reader',
    name: 'PDFReader',
    component: () => import('@/views/PDFReader.vue'),
    meta: { tab: 'reader', title: '在线阅读' },
  },
  {
    path: '/admin',
    name: 'AdminPanel',
    component: () => import('@/views/AdminPanel.vue'),
    meta: { tab: 'admin', title: '系统管理', requireAdmin: true },
  },
  {
    path: '/login',
    name: 'LoginView',
    component: () => import('@/views/LoginView.vue'),
    meta: { tab: null, title: '登录' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
