<script setup lang="ts">
import { ref } from 'vue'
import type { ConversationItem } from '@/types'

defineProps<{
  conversations: ConversationItem[]
  activeId: number | null
}>()

const emit = defineEmits<{
  new: []
  select: [id: number]
  delete: [id: number]
  rename: [id: number, title: string]
}>()

// 正在重命名的会话 id（null = 没有）
const editingId = ref<number | null>(null)
const editTitle = ref('')

function startEdit(conversation: ConversationItem) {
  editingId.value = conversation.id
  editTitle.value = conversation.title || ''
}

function commitEdit() {
  if (editingId.value === null) return

  const id = editingId.value
  const title = editTitle.value.trim()
  editingId.value = null

  if (title) emit('rename', id, title)
}

function cancelEdit() {
  editingId.value = null
}
</script>

<template>
  <aside class="sidebar">
    <button
      class="new-chat"
      @click="emit('new')"
    >
      + 新建对话
    </button>

    <div class="conversation-list">
      <div
        v-for="c in conversations"
        :key="c.id"
        class="conversation"
        :class="{ active: c.id === activeId }"
        @click="emit('select', c.id)"
      >
        <input
          v-if="editingId === c.id"
          v-model="editTitle"
          class="edit-input"
          @click.stop
          @keydown.enter="commitEdit"
          @keydown.esc="cancelEdit"
          @blur="commitEdit"
        />

        <template v-else>
          <span
            class="title"
            title="双击重命名"
            @dblclick.stop="startEdit(c)"
          >
            {{ c.title || '未命名对话' }}
          </span>
          <button
            class="delete-btn"
            @click.stop="emit('delete', c.id)"
          >
            删除
          </button>
        </template>
      </div>

      <p
        v-if="!conversations.length"
        class="empty"
      >
        还没有对话
      </p>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 240px;
  padding: 16px;
  background: #f5f5f5;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.new-chat {
  width: 100%;
  padding: 10px;
  border: 1px solid #ddd;
  border-radius: 8px;
  background: white;
  cursor: pointer;
}

.conversation-list {
  margin-top: 20px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-y: auto;
}

.conversation {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  padding: 10px;
  border-radius: 8px;
  cursor: pointer;
}

.conversation:hover {
  background: #e5e5e5;
}

.conversation.active {
  background: #dbeafe;
}

.title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.edit-input {
  flex: 1;
  min-width: 0;
  padding: 4px 6px;
  border: 1px solid #1677ff;
  border-radius: 4px;
  font-size: 14px;
  font-family: inherit;
}

.delete-btn {
  flex-shrink: 0;
  padding: 2px 8px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: white;
  color: #888;
  font-size: 12px;
  cursor: pointer;
}

.delete-btn:hover {
  color: #cf1322;
  border-color: #ffa39e;
  background: #fff1f0;
}

.empty {
  padding: 10px;
  color: #999;
  font-size: 13px;
}
</style>
