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
