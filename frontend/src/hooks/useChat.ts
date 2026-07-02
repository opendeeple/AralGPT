import { useState, useCallback } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import { streamChat } from '../services/api'
import { applySegmentEvent } from './segmentEvents'
import { toastError } from '../lib/toast'
import type {
  ChatMessage,
  UserMsg,
  AssistantMsg,
  ApiMessage,
  ApiContentText,
  ApiContentImage,
  Media,
  Segment,
  TextSeg,
} from '../types'

// Message shape:
//   user:      { id, role, content (string), media }
//   assistant: { id, role, segments, thinking, media, isStreaming, isError }
//
// segments — see segmentEvents.ts for the shared TextSeg/LexCallSeg/SubCallSeg shape.

function getTextContent(message: ChatMessage): string {
  if (!('segments' in message)) return message.content || ''
  return message.segments
    .filter((s): s is TextSeg => s.type === 'text')
    .map(s => s.text)
    .join('')
}

function toApiMessages(messages: ChatMessage[]): ApiMessage[] {
  return messages.map((msg) => {
    const content = 'segments' in msg ? getTextContent(msg) : (msg.content || '')
    if (!msg.media || msg.media.length === 0) {
      return { role: msg.role, content }
    }
    const parts: (ApiContentText | ApiContentImage)[] = []
    if (content) parts.push({ type: 'text', text: content })
    for (const item of msg.media) {
      parts.push({ type: 'image_url', image_url: { url: item.data_url } })
    }
    return { role: msg.role, content: parts }
  })
}

async function streamInto(
  apiMessages: ApiMessage[],
  assistantId: string,
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>,
  setIsStreaming: Dispatch<SetStateAction<boolean>>
): Promise<void> {
  setIsStreaming(true)

  try {
    for await (const chunk of streamChat(apiMessages)) {
      setMessages((prev) =>
        prev.map((m) => {
          if (m.id !== assistantId) return m
          // assistantId always identifies an AssistantMsg
          const a = m as AssistantMsg

          if (chunk.type === 'thinking') {
            return { ...a, thinking: (a.thinking || '') + chunk.text }
          }

          if (chunk.type === 'error') {
            const segs: Segment[] = [...a.segments, { type: 'text', text: `Xato: ${chunk.error}` }]
            return { ...a, segments: segs, isError: true }
          }

          if (chunk.type === 'token' || chunk.type === 'tool_start' || chunk.type === 'tool_result') {
            return { ...a, segments: applySegmentEvent(a.segments, chunk) }
          }

          if (chunk.type === 'articles') {
            return { ...a, articles: chunk.items || [] }
          }

          return m
        })
      )
    }
  } catch (err) {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === assistantId
          ? { ...(m as AssistantMsg), segments: [{ type: 'text', text: `Xato: ${(err as Error).message}` }], isError: true }
          : m
      )
    )
    toastError('Javob olishda xatolik yuz berdi')
  } finally {
    setMessages((prev) =>
      prev.map((m) => (m.id === assistantId ? { ...(m as AssistantMsg), isStreaming: false } : m))
    )
    setIsStreaming(false)
  }
}

function makeAssistantMsg(id: string): AssistantMsg {
  return {
    id,
    role: 'assistant',
    segments: [],
    thinking: '',
    articles: [],
    media: [],
    isStreaming: true,
    isError: false,
    createdAt: Date.now(),
  }
}

function formatTime(ts: number): string {
  const d = new Date(ts)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isStreaming, setIsStreaming] = useState(false)

  const sendMessage = useCallback(
    async (text: string, media: Media[] = []) => {
      if (isStreaming) return
      const userMsg: UserMsg = { id: crypto.randomUUID(), role: 'user', content: text, media, createdAt: Date.now() }
      const assistantId = crypto.randomUUID()
      const nextMessages = [...messages, userMsg]
      setMessages([...nextMessages, makeAssistantMsg(assistantId)])
      await streamInto(toApiMessages(nextMessages), assistantId, setMessages, setIsStreaming)
    },
    [messages, isStreaming]
  )

  const retryMessage = useCallback(
    async (assistantMsgId: string) => {
      if (isStreaming) return
      const idx = messages.findIndex((m) => m.id === assistantMsgId)
      if (idx < 1 || messages[idx - 1].role !== 'user') return
      const prevMessages = messages.slice(0, idx)
      const assistantId = crypto.randomUUID()
      setMessages([...prevMessages, makeAssistantMsg(assistantId)])
      await streamInto(toApiMessages(prevMessages), assistantId, setMessages, setIsStreaming)
    },
    [messages, isStreaming]
  )

  const editMessage = useCallback(
    (userMsgId: string): { content: string; media: Media[] } | null => {
      const idx = messages.findIndex((m) => m.id === userMsgId)
      if (idx === -1) return null
      // userMsgId always identifies a UserMsg
      const msg = messages[idx] as UserMsg
      setMessages(messages.slice(0, idx))
      return { content: msg.content, media: msg.media }
    },
    [messages]
  )

  const clearMessages = useCallback(() => setMessages([]), [])

  return { messages, sendMessage, retryMessage, editMessage, isStreaming, clearMessages }
}

export { getTextContent, formatTime }
