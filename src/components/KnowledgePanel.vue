<script setup lang="ts">
import { onMounted, ref } from 'vue'
import type { KnowledgeDoc } from '@/types'
import { deleteDocument, fetchDocuments, uploadDocument } from '@/service/chat'

const emit = defineEmits<{ close: [] }>()

const docs = ref<KnowledgeDoc[]>([])
const title = ref('')
const content = ref('')
const loading = ref(false)
const uploading = ref(false)
const error = ref('')

function messageOf(err: unknown): string {
  return err instanceof Error ? err.message : '未知错误'
}

async function load() {
  loading.value = true
  try {
    docs.value = await fetchDocuments()
  } catch (err) {
    error.value = `加载文档列表失败：${messageOf(err)}`
  } finally {
    loading.value = false
  }
}

async function handleUpload() {
  if (!title.value.trim() || !content.value.trim()) return

  uploading.value = true
  error.value = ''
  try {
    const doc = await uploadDocument(title.value.trim(), content.value.trim())
    docs.value.push(doc)
    title.value = ''
    content.value = ''
  } catch (err) {
    error.value = `上传失败：${messageOf(err)}`
  } finally {
    uploading.value = false
  }
}

async function handleDelete(docId: string) {
  error.value = ''
  try {
    await deleteDocument(docId)
    docs.value = docs.value.filter((d) => d.doc_id !== docId)
  } catch (err) {
    error.value = `删除失败：${messageOf(err)}`
  }
}

onMounted(load)
</script>

<template>
  <div
    class="overlay"
    @click.self="emit('close')"
  >
    <div class="panel">
      <div class="head">
        <h3>知识库</h3>
        <button
          class="close-btn"
          @click="emit('close')"
        >
          关闭
        </button>
      </div>

      <div class="upload">
        <input
          v-model="title"
          placeholder="文档标题"
        />
        <textarea
          v-model="content"
          placeholder="粘贴文档内容（txt / md / 笔记都可以）"
          rows="6"
        />
        <button
          class="primary"
          :disabled="uploading || !title.trim() || !content.trim()"
          @click="handleUpload"
        >
          {{ uploading ? '上传中…（切块 + 向量化）' : '上传' }}
        </button>
      </div>

      <div class="list">
        <p
          v-if="loading"
          class="hint"
        >
          加载中…
        </p>
        <p
          v-else-if="!docs.length"
          class="hint"
        >
          还没有文档。上传后，勾选顶部「知识库」就能基于它问答。
        </p>
        <div
          v-for="doc in docs"
          :key="doc.doc_id"
          class="doc"
        >
          <span class="doc-title">{{ doc.title }}</span>
          <span class="doc-chunks">{{ doc.chunks }} 块</span>
          <button
            class="danger"
            @click="handleDelete(doc.doc_id)"
          >
            删除
          </button>
        </div>
      </div>

      <p
        v-if="error"
        class="error"
      >
        {{ error }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 20;
}

.panel {
  width: min(640px, 90vw);
  max-height: 85vh;
  overflow-y: auto;
  padding: 20px;
  background: white;
  border-radius: 12px;
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.head h3 {
  margin: 0;
  font-size: 16px;
}

.close-btn {
  padding: 4px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: white;
  cursor: pointer;
}

.upload {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-bottom: 16px;
  border-bottom: 1px solid #eee;
}

.upload input,
.upload textarea {
  padding: 10px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-family: inherit;
  font-size: 14px;
  resize: vertical;
}

.primary {
  align-self: flex-start;
  padding: 8px 20px;
  border: none;
  border-radius: 8px;
  background: #1677ff;
  color: white;
  cursor: pointer;
}

.primary:disabled {
  background: #d9d9d9;
  cursor: not-allowed;
}

.list {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.hint {
  color: #999;
  font-size: 13px;
}

.doc {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
  border: 1px solid #eee;
  border-radius: 8px;
}

.doc-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.doc-chunks {
  color: #999;
  font-size: 12px;
}

.danger {
  padding: 2px 10px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: white;
  color: #cf1322;
  font-size: 12px;
  cursor: pointer;
}

.error {
  margin-top: 12px;
  color: #cf1322;
  font-size: 13px;
}
</style>
