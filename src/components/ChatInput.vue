<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  generating?: boolean
}>()

const emit = defineEmits<{
  send: [message: string]
  stop: []
}>()

const message = ref('')

function handleSend() {
  if (props.generating) return
  if (!message.value.trim()) return

  emit('send', message.value)

  message.value = ''
}

function handleStop() {
  emit('stop')
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    handleSend()
  }
}
</script>

<template>
  <div class="chat-input">
    <textarea
      v-model="message"
      placeholder="输入消息..."
      :disabled="generating"
      @keydown="handleKeydown"
    />

    <button
      class="send-btn"
      :class="{ stop: generating }"
      :disabled="!generating && !message.trim()"
      :title="generating ? '停止生成' : '发送'"
      @click="generating ? handleStop() : handleSend()"
    >
      {{ generating ? '■' : '↑' }}
    </button>
  </div>
</template>

<style scoped>
.chat-input {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  padding: 16px;
  border-top: 1px solid #eee;
}

.chat-input textarea {
  flex: 1;
  padding: 12px;
  border: 1px solid #ddd;
  border-radius: 8px;
  resize: none;
  font-family: inherit;
  min-height: 48px;
}

.send-btn {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border: none;
  border-radius: 50%;
  background: #1677ff;
  color: white;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  transition: background 0.15s;
}

.send-btn.stop {
  background: #ff4d4f;
  font-size: 12px;
}

.send-btn:disabled {
  background: #d9d9d9;
  cursor: not-allowed;
}

.chat-input textarea:disabled {
  background: #f5f5f5;
  color: #999;
  cursor: not-allowed;
}
</style>
