<script setup lang="ts">
import type { Message } from '@/types'

defineProps<{ message: Message }>()
</script>

<template>
  <div
    class="message"
    :class="[message.role, { error: message.error }]"
  >
    <div
      v-if="message.toolCalls?.length"
      class="tool-calls"
    >
      <div
        v-for="(call, index) in message.toolCalls"
        :key="index"
        class="tool-call"
      >
        <span class="tool-name">🔧 {{ call.name }}</span>
        <span class="tool-result">→ {{ call.result }}</span>
      </div>
    </div>

    {{ message.content }}

    <div
      v-if="message.sources?.length"
      class="sources"
    >
      <span class="sources-label">📚 引用：</span>
      <span
        v-for="(src, index) in message.sources"
        :key="index"
        class="source"
      >
        [{{ index + 1 }}] {{ src.title }}
      </span>
    </div>

    <span
      v-if="message.model && !message.error"
      class="model-tag"
    >
      {{ message.model }}
    </span>
  </div>
</template>

<style scoped>
.message {
  width: fit-content;
  max-width: 70%;
  margin-bottom: 16px;
  padding: 10px 14px;
  border-radius: 10px;
  white-space: pre-wrap;
}

.user {
  margin-left: auto;
  background: #e3f2fd;
}

.assistant {
  margin-right: auto;
  background: #f5f5f5;
}

.message.error {
  background: #fff1f0;
  border: 1px solid #ffa39e;
  color: #cf1322;
}

.tool-calls {
  margin-bottom: 8px;
}

.tool-call {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 6px 8px;
  margin-bottom: 4px;
  border-left: 3px solid #1677ff;
  background: #f0f7ff;
  border-radius: 4px;
  font-size: 12px;
}

.tool-name {
  color: #1677ff;
  font-weight: 600;
}

.tool-result {
  color: #666;
}

.model-tag {
  display: block;
  margin-top: 6px;
  font-size: 11px;
  color: #999;
  text-align: right;
}

.sources {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #ddd;
  font-size: 12px;
  color: #666;
}

.sources-label {
  color: #1677ff;
}

.source {
  margin-right: 8px;
}
</style>
