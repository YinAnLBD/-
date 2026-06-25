<template>
  <div class="extracted-info">
    <h3><i class="fas fa-microscope"></i> 关键信息提取</h3>
    <div class="info-grid">
      <div class="info-card" v-if="data.research_background">
        <h4>🔍 研究背景</h4>
        <p>{{ data.research_background }}</p>
      </div>
      <div class="info-card" v-if="data.research_question">
        <h4>❓ 研究问题</h4>
        <p>{{ data.research_question }}</p>
      </div>
      <div class="info-card" v-if="data.method">
        <h4>⚙️ 研究方法</h4>
        <p>{{ data.method }}</p>
      </div>
      <div class="info-card" v-if="data.experiment">
        <h4>🧪 实验设计</h4>
        <p>{{ data.experiment }}</p>
      </div>
      <div class="info-card" v-if="data.result">
        <h4>📊 研究结果</h4>
        <p>{{ data.result }}</p>
      </div>
      <div class="info-card" v-if="data.innovation">
        <h4>💡 创新点</h4>
        <p>{{ data.innovation }}</p>
      </div>
      <div class="info-card limitation" v-if="data.limitation">
        <h4>⚠️ 局限性</h4>
        <p>{{ data.limitation }}</p>
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  data: { type: Object, required: true },
})
</script>

<style scoped>
.extracted-info { margin-bottom: 20px; }
.extracted-info h3 { font-size: 16px; margin-bottom: 12px; }
.info-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.info-card {
  background: white; border: 1px solid var(--border);
  border-radius: 12px; padding: 16px;
}
.info-card:nth-child(1), .info-card:nth-child(2) { grid-column: span 2; }
.info-card h4 { font-size: 13px; margin-bottom: 6px; }
.info-card p { font-size: 13px; line-height: 1.7; color: var(--text-secondary); }
.info-card.limitation { border-color: rgba(230,162,60,0.3); background: rgba(230,162,60,0.03); }
</style>
