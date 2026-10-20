<script setup lang="ts">
import type { ConversationItem } from '@/types'

defineProps<{
  conversations: ConversationItem[]
  activeId: number | null
}>()

const emit = defineEmits<{
  new: []
  select: [id: number]
  delete: [id: number]
}>()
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
        <span class="title">{{ c.title || '未命名对话' }}</span>
        <button
          class="delete-btn"
          @click.stop="emit('delete', c.id)"
        >
          删除
        </button>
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
