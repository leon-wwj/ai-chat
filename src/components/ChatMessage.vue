<script setup lang="ts">
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'
import type { Message } from '@/types'

const props = defineProps<{ message: Message }>()

// html: false —— 模型输出里的 HTML 会被转义而不是执行，防 XSS
const md = new MarkdownIt({ html: false, breaks: true, linkify: true })

const rendered = computed(() => md.render(props.message.content || ''))

interface GroupedSource {
  title: string
  count: number
  tooltip: string
}

// 引用去重：同一篇文档的多个块合成一条，悬停可看原文片段
const groupedSources = computed<GroupedSource[]>(() => {
  const sources = props.message.sources ?? []
  const map = new Map<string, { title: string; count: number; texts: string[] }>()

  for (const src of sources) {
    const entry = map.get(src.doc_id)
    if (entry) {
      entry.count += 1
      entry.texts.push(src.text)
    } else {
      map.set(src.doc_id, { title: src.title, count: 1, texts: [src.text] })
    }
  }

  return [...map.values()].map((entry) => ({
    title: entry.title,
    count: entry.count,
    tooltip: entry.texts
      .slice(0, 3)
      .map((text, i) => `[${i + 1}] ${text.replace(/\s+/g, ' ').slice(0, 120)}…`)
      .join('\n\n')
  }))
})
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

    <!-- 错误消息：原样输出，不渲染 markdown -->
    <div
      v-if="message.error"
      class="plain"
    >
      {{ message.content }}
    </div>
    <div
      v-else
      class="markdown"
      v-html="rendered"
    />

    <div
      v-if="groupedSources.length"
      class="sources"
    >
      <span class="sources-label">📚 引用：</span>
      <span
        v-for="(src, index) in groupedSources"
        :key="index"
        class="source"
        :title="src.tooltip"
      >{{ src.title }}<template v-if="src.count > 1"> ×{{ src.count }}</template></span>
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
}

.plain {
  white-space: pre-wrap;
}

/* markdown 渲染后靠标签自带间距，不能再叠 pre-wrap */
.markdown {
  white-space: normal;
  line-height: 1.6;
  font-size: 14px;
}

.markdown :deep(p) {
  margin: 0 0 8px;
}

.markdown :deep(p:last-child) {
  margin-bottom: 0;
}

.markdown :deep(ul),
.markdown :deep(ol) {
  margin: 0 0 8px;
  padding-left: 20px;
}

.markdown :deep(li) {
  margin-bottom: 2px;
}

.markdown :deep(code) {
  padding: 2px 4px;
  background: #eef1f5;
  border-radius: 3px;
  font-family: Consolas, monospace;
  font-size: 13px;
}

.markdown :deep(pre) {
  margin: 0 0 8px;
  padding: 10px;
  background: #1e1e1e;
  color: #d4d4d4;
  border-radius: 6px;
  overflow-x: auto;
}

.markdown :deep(pre code) {
  padding: 0;
  background: none;
  color: inherit;
}

.markdown :deep(strong) {
  font-weight: 600;
}

.markdown :deep(a) {
  color: #1677ff;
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
  cursor: help;
  border-bottom: 1px dotted #aaa;
}
</style>
