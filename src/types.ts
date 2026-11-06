export interface ChatSettings {
  apiKey: string
  baseURL: string
  model: string
}

export interface ChatMessage {
  role: 'system' | 'user' | 'assistant'
  content: string
}

export interface Message extends ChatMessage {
  id: number
  error?: boolean
  system?: boolean
  model?: string
  /** 工具模式下，这条回复调用过的工具（按顺序） */
  toolCalls?: ToolCallRecord[]
}

export interface ToolCallRecord {
  name: string
  arguments: string
  result: string
}

export interface ChatResponse {
  role: 'system' | 'user' | 'assistant'
  content: string
  model?: string
}

export type ChatStatus =
  | 'idle'
  | 'sending'
  | 'streaming'
  | 'done'
  | 'error'
  | 'aborted'

export interface ConversationItem {
  id: number
  title: string
  created_at: string
  updated_at: string
}

export interface StoredMessage {
  id: number
  role: 'system' | 'user' | 'assistant'
  content: string
  model: string | null
  status: 'complete' | 'interrupted' | 'error'
  created_at: string
}
