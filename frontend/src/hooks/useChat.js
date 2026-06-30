import { useState, useCallback } from 'react'
import { streamChat } from '../services/api'

function toApiMessages(messages) {
  return messages.map((msg) => {
    if (!msg.media || msg.media.length === 0) {
      return { role: msg.role, content: msg.content }
    }
    const parts = []
    if (msg.content) parts.push({ type: 'text', text: msg.content })
    for (const item of msg.media) {
      const urls = item.type === 'image' ? [item.data_url] : item.frames
      for (const url of urls) {
        parts.push({ type: 'image_url', image_url: { url } })
      }
    }
    return { role: msg.role, content: parts }
  })
}

async function streamInto(apiMessages, assistantId, setMessages, setIsStreaming) {
  setIsStreaming(true)
  try {
    for await (const chunk of streamChat(apiMessages)) {
      setMessages((prev) =>
        prev.map((m) => {
          if (m.id !== assistantId) return m
          if (chunk.type === 'thinking') {
            const events = [...(m.events || [])]
            const last = events[events.length - 1]
            if (last && last.type === 'thinking') {
              events[events.length - 1] = { ...last, text: last.text + chunk.text }
            } else {
              events.push({ type: 'thinking', text: chunk.text })
            }
            return { ...m, events }
          }
          if (chunk.type === 'token') return { ...m, content: m.content + chunk.text }
          if (chunk.type === 'tool_start') {
            const call = { type: 'tool_call', name: chunk.name, args: chunk.args, status: 'running' }
            return { ...m, events: [...(m.events || []), call] }
          }
          if (chunk.type === 'tool_result') {
            const events = (m.events || []).map((e) =>
              e.type === 'tool_call' && e.name === chunk.name && e.status === 'running'
                ? { ...e, status: 'done', title: chunk.title, totalFound: chunk.total_found, returned: chunk.returned, results: chunk.results, summary: chunk.summary, error: chunk.error }
                : e
            )
            return { ...m, events }
          }
          return m
        })
      )
    }
  } catch (err) {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === assistantId ? { ...m, content: `Error: ${err.message}`, isError: true } : m
      )
    )
  } finally {
    setMessages((prev) =>
      prev.map((m) => (m.id === assistantId ? { ...m, isStreaming: false } : m))
    )
    setIsStreaming(false)
  }
}

export function useChat() {
  const [messages, setMessages] = useState([])
  const [isStreaming, setIsStreaming] = useState(false)

  const sendMessage = useCallback(
    async (text, media = []) => {
      if (isStreaming) return

      const userMsg = { id: crypto.randomUUID(), role: 'user', content: text, media }
      const assistantId = crypto.randomUUID()
      const assistantMsg = {
        id: assistantId, role: 'assistant', content: '', events: [],
        media: [], isStreaming: true, isError: false,
      }

      const nextMessages = [...messages, userMsg]
      setMessages([...nextMessages, assistantMsg])
      await streamInto(toApiMessages(nextMessages), assistantId, setMessages, setIsStreaming)
    },
    [messages, isStreaming]
  )

  const retryMessage = useCallback(
    async (assistantMsgId) => {
      if (isStreaming) return

      const idx = messages.findIndex((m) => m.id === assistantMsgId)
      if (idx < 1 || messages[idx - 1].role !== 'user') return

      const prevMessages = messages.slice(0, idx)
      const assistantId = crypto.randomUUID()
      const assistantMsg = {
        id: assistantId, role: 'assistant', content: '', events: [],
        media: [], isStreaming: true, isError: false,
      }

      setMessages([...prevMessages, assistantMsg])
      await streamInto(toApiMessages(prevMessages), assistantId, setMessages, setIsStreaming)
    },
    [messages, isStreaming]
  )

  const editMessage = useCallback(
    (userMsgId) => {
      const idx = messages.findIndex((m) => m.id === userMsgId)
      if (idx === -1) return null
      const msg = messages[idx]
      setMessages(messages.slice(0, idx))
      return { content: msg.content, media: msg.media }
    },
    [messages]
  )

  const clearMessages = useCallback(() => setMessages([]), [])

  return { messages, sendMessage, retryMessage, editMessage, isStreaming, clearMessages }
}
