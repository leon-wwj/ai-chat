<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import type {
  Message,
  ChatSettings as Settings,
  ChatMessage,
  ChatStatus,
  StoredMessage,
  ConversationItem
} from '@/types'

import ChatSidebar from '@/components/ChatSidebar.vue'
import ChatWindow from '@/components/ChatWindow.vue'
import ChatInput from '@/components/ChatInput.vue'
import ChatSettings from '@/components/ChatSettings.vue'
import KnowledgePanel from '@/components/KnowledgePanel.vue'
import {
  createConversation,
  deleteConversation,
  fetchConversationMessages,
  fetchConversations,
  fetchModels,
  renameConversation,
  sendWithKnowledge,
  sendWithTools,
  streamChat
} from '@/service/chat'

const DEFAULT_SETTINGS: Settings = {
  apiKey: '',
  baseURL: 'https://api.deepseek.com',
  model: 'deepseek-flash'
}

const SYSTEM_PROMPT = '你是一个专业、准确、简洁的 AI 助手。'

function loadSettings(): Settings {
  try {
    const raw = localStorage.getItem('ai-chat-settings')
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<Settings>
      return { ...DEFAULT_SETTINGS, ...parsed }
    }
    return { ...DEFAULT_SETTINGS }
  } catch {
    return { ...DEFAULT_SETTINGS }
  }
}

const messages = ref<Message[]>([])
const settings = reactive<Settings>(loadSettings())
const showSettings = ref(false)

let nextId = 1
const status = ref<ChatStatus>('idle')
const conversationId = ref<number | null>(null)
// 工具模式：走非流式 /chat/tools，模型可以调用后端定义的工具
const useTools = ref(false)
// 知识库模式：走 RAG（检索后再让模型回答），优先级高于工具模式
const useKnowledge = ref(false)
const showKnowledge = ref(false)

const isActive = computed(
  () => status.value === 'sending' || status.value === 'streaming'
)

let abortController: AbortController | null = null

function handleStop() {
  abortController?.abort()
}

onBeforeUnmount(() => {
  abortController?.abort()
})

function loadModels(): string[] {
  try {
    const raw = localStorage.getItem('ai-chat-models')
    return raw ? (JSON.parse(raw) as string[]) : []
  } catch {
    return []
  }
}

const MODEL_PRESETS = ['deepseek-flash', 'deepseek-v4-pro']
const models = ref<string[]>(loadModels())

const modelOptions = computed(() =>
  models.value.length ? models.value : MODEL_PRESETS
)

async function refreshModels() {
  if (!settings.apiKey) return
  try {
    const list = await fetchModels(settings)
    if (list.length) {
      models.value = list
      localStorage.setItem('ai-chat-models', JSON.stringify(list))
    }
  } catch (error) {
    // 拉取失败不阻断聊天：保留现有列表（回退到模型预设）即可。
    // 但要留痕，否则"模型列表为什么不是最新的"这类问题无从排查。
    console.warn('[ai-chat] 拉取模型列表失败，沿用本地列表', error)
  }
}

const conversations = ref<ConversationItem[]>([])

async function loadConversations() {
  try {
    conversations.value = await fetchConversations()
  } catch (error) {
    console.warn('[ai-chat] 加载会话列表失败', error)
  }
}

async function switchTo(id: number) {
  conversationId.value = id
  try {
    const stored = await fetchConversationMessages(id)
    messages.value = stored.map((m: StoredMessage) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      model: m.model ?? undefined
    }))
    // 本地自增 id 接着数据库 id 往后排，避免 key 冲突
    nextId = Math.max(0, ...stored.map((m) => m.id)) + 1
  } catch (error) {
    console.warn('[ai-chat] 加载会话历史失败', error)
  }
}

// 用户手动操作过（新建/切换）后就不再自动恢复到最近会话，避免把界面覆盖掉
let userInteracted = false

async function initConversation() {
  await loadConversations()
  if (userInteracted) return
  const latest = conversations.value[0]
  if (latest) await switchTo(latest.id)
}

function handleNewConversation() {
  // 生成中也能点：先停掉当前生成再开新会话（用户意图很明确）
  abortController?.abort()
  conversationId.value = null
  messages.value = []
  nextId = 1
  status.value = 'idle'
  userInteracted = true
}

async function handleSelectConversation(id: number) {
  if (isActive.value) return
  userInteracted = true
  await switchTo(id)
}

async function handleDeleteById(id: number) {
  try {
    await deleteConversation(id)
    await loadConversations()
    // 删的正好是当前会话 → 切到最近一个；一个都没有就回到空白
    if (conversationId.value === id) {
      const next = conversations.value[0]
      if (next) await switchTo(next.id)
      else handleNewConversation()
    }
  } catch (error) {
    // 失败必须让用户看见，否则就是"点了没反应"
    console.warn('[ai-chat] 删除会话失败', error)
    messages.value.push({
      id: nextId++,
      role: 'assistant',
      content: `删除会话失败：${error instanceof Error ? error.message : '未知错误'}`,
      error: true,
      system: true
    })
  }
}

async function handleRenameConversation(id: number, title: string) {
  try {
    await renameConversation(id, title)
    await loadConversations()
  } catch (error) {
    console.warn('[ai-chat] 重命名会话失败', error)
  }
}

onMounted(() => {
  if (settings.apiKey && !models.value.length) refreshModels()
  initConversation()
})

function handleSaveSettings(newSettings: Settings) {
  Object.assign(settings, newSettings)
  localStorage.setItem('ai-chat-settings', JSON.stringify(settings))
  showSettings.value = false
  refreshModels()
}

function handleModelChange() {
  localStorage.setItem('ai-chat-settings', JSON.stringify(settings))
}

async function handleSend(message: string) {
  if (isActive.value) return

  if (!settings.apiKey) {
    messages.value.push({
      id: nextId++,
      role: 'assistant',
      content: '请先点击"API 设置"填入你的 API Key。',
      system: true
    })
    return
  }

  // 先锁住：下面建会话需要 await，期间不能被重复点击
  status.value = 'sending'

  // 还没有会话就建一个（标题取首条消息）；建失败也继续聊，只是本轮不落库
  if (conversationId.value === null) {
    try {
      const conv = await createConversation(message.slice(0, 30))
      conversationId.value = conv.id
      await loadConversations()
    } catch (error) {
      console.warn('[ai-chat] 创建会话失败，本轮对话不会落库', error)
    }
  }

  messages.value.push({
    id: nextId++,
    role: 'user',
    content: message
  })

  const assistantId = nextId++
  messages.value.push({
    id: assistantId,
    role: 'assistant',
    content: '',
    model: settings.model
  })

  abortController = new AbortController()

  try {
    const history: ChatMessage[] = [
      { role: 'system', content: SYSTEM_PROMPT },
      ...messages.value
        .filter((m) => m.id !== assistantId && !m.system)
        .map((m) => ({ role: m.role, content: m.content }))
    ]

    // 知识库模式优先级最高：检索 → 拼 prompt → 回答（非流式）
    if (useKnowledge.value) {
      const resp = await sendWithKnowledge(history, settings)
      const target = messages.value.find((m) => m.id === assistantId)
      if (target) {
        target.content = resp.content
        target.model = resp.model
        target.sources = resp.sources ?? []
      }
      status.value = 'done'
      return
    }

    if (useTools.value) {
      // 工具模式：非流式。后端自己跑"模型要工具 → 执行 → 再请求"的循环
      const resp = await sendWithTools(history, settings)
      const target = messages.value.find((m) => m.id === assistantId)
      if (target) {
        target.content = resp.content
        target.model = resp.model
        target.toolCalls = resp.tool_calls ?? []
      }
      status.value = 'done'
      return
    }

    await streamChat(history, settings, {
      onModel: (model: string) => {
        const target = messages.value.find((m) => m.id === assistantId)
        if (target) target.model = model
      },
      onDelta: (delta: string) => {
        status.value = 'streaming'
        const target = messages.value.find((m) => m.id === assistantId)
        if (target) target.content += delta
      },
      onDone: () => {
        status.value = 'done'
      },
      onError: (err: string) => {
        status.value = 'error'
        const target = messages.value.find((m) => m.id === assistantId)
        if (target) {
          target.content = err
          target.error = true
          target.system = true
        }
      }
    }, abortController.signal, conversationId.value ?? undefined)
  } catch (error) {
    const target = messages.value.find((m) => m.id === assistantId)

    if (error instanceof DOMException && error.name === 'AbortError') {
      status.value = 'aborted'
      if (target) {
        // 已经生成的部分要留着，只在末尾标一句；完全没生成才只显示"（已停止）"
        target.content = target.content
          ? `${target.content}（已停止）`
          : '（已停止）'
      }
    } else {
      status.value = 'error'
      const detail = error instanceof Error ? error.message : '未知错误'
      if (target) {
        target.content = `请求失败：${detail}`
        target.error = true
        target.system = true
      }
    }
  } finally {
    abortController = null
    // 会话标题/排序可能变了，刷新列表（失败也不影响主流程）
    loadConversations()
  }
}
</script>

<template>
  <div class="chat-view">
    <ChatSidebar
      :conversations="conversations"
      :active-id="conversationId"
      @new="handleNewConversation"
      @select="handleSelectConversation"
      @delete="handleDeleteById"
      @rename="handleRenameConversation"
    />

    <div class="chat-main">
      <div class="chat-header">
        <select
          v-model="settings.model"
          class="model-select"
          @change="handleModelChange"
        >
          <option
            v-for="m in modelOptions"
            :key="m"
            :value="m"
          >
            {{ m }}
          </option>
          <option
            v-if="!modelOptions.includes(settings.model)"
            :value="settings.model"
          >
            {{ settings.model }}
          </option>
        </select>

        <label class="tool-toggle">
          <input
            v-model="useTools"
            type="checkbox"
          />
          工具模式
        </label>

        <label class="tool-toggle">
          <input
            v-model="useKnowledge"
            type="checkbox"
          />
          知识库
        </label>

        <button
          class="settings-btn"
          @click="showKnowledge = true"
        >
          管理知识库
        </button>

        <button
          class="settings-btn"
          @click="showSettings = true"
        >
          API 设置
        </button>
      </div>

      <ChatWindow
        :messages="messages"
        :status="status"
      />

      <ChatInput
        :generating="isActive"
        @send="handleSend"
        @stop="handleStop"
      />
    </div>

    <ChatSettings
      v-if="showSettings"
      :settings="settings"
      @save="handleSaveSettings"
      @close="showSettings = false"
    />

    <KnowledgePanel
      v-if="showKnowledge"
      @close="showKnowledge = false"
    />
  </div>
</template>

<style scoped>
.chat-view {
  display: flex;
  height: 100vh;
}

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid #eee;
}

.model-select {
  padding: 6px 10px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: white;
  cursor: pointer;
}

.tool-toggle {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  color: #666;
  cursor: pointer;
  user-select: none;
}

.settings-btn {
  padding: 6px 14px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: white;
  cursor: pointer;
}
</style>
