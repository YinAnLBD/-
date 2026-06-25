<template>
  <div
    class="upload-zone"
    @click="$refs.fileInput.click()"
    @dragover.prevent
    @drop.prevent="$emit('drop', $event)"
  >
    <div class="icon"><i class="fas fa-cloud-upload-alt"></i></div>
    <h3>拖拽或点击上传论文 PDF</h3>
    <p>支持 PDF 格式，自动解析并构建知识库</p>
    <input
      type="file"
      ref="fileInput"
      accept=".pdf"
      @change="$emit('upload', $event)"
      style="display:none"
    />
    <button class="btn btn-primary" style="margin-top:14px" @click.stop="$refs.fileInput.click()">
      <i class="fas fa-upload"></i> 选择 PDF 文件
    </button>
    <div v-if="msg" class="msg" :class="msgType">
      <span v-if="msgType==='info'"><span class="spinner dark"></span> </span>
      <i v-else-if="msgType==='success'" class="fas fa-check-circle"></i>
      <i v-else-if="msgType==='error'" class="fas fa-exclamation-circle"></i>
      {{ msg }}
    </div>
  </div>
</template>

<script setup>
defineProps({
  msg: { type: String, default: '' },
  msgType: { type: String, default: 'info' },
})
defineEmits(['upload', 'drop'])
</script>

<style scoped>
.upload-zone {
  border: 2px dashed rgba(64,158,255,0.35);
  border-radius: 16px;
  padding: 32px;
  text-align: center;
  cursor: pointer;
  transition: all 0.3s;
  background: linear-gradient(135deg, rgba(64,158,255,0.04), rgba(64,158,255,0.08));
  margin-bottom: 24px;
}
.upload-zone:hover {
  border-color: var(--primary);
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(64,158,255,0.12);
}
.upload-zone .icon { font-size: 42px; color: var(--primary); opacity: 0.8; margin-bottom: 8px; }
.upload-zone h3 { font-size: 15px; font-weight: 600; margin-bottom: 4px; }
.upload-zone p { font-size: 13px; color: var(--text-secondary); }
</style>
