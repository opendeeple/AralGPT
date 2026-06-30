import { useState, useCallback } from 'react'
import { streamChat } from '../services/api'

// Message shape:
//   user:      { id, role, content (string), media }
//   assistant: { id, role, segments, thinking, media, isStreaming, isError }
//
// segments: Array of TextSeg | LexCallSeg
//   TextSeg:    { type: 'text', text }
//   LexCallSeg: { type: 'tool_call', name: 'lex', args, status: 'running'|'done',
//                 summary, error,
//                 subSegments: Array of TextSeg | SubCallSeg }
//   SubCallSeg: { type: 'tool_call', name: 'list_lex_documents'|'read_lex', args, status,
//                 -- list_lex_documents done: totalFound, returned, results
//                 -- read_lex done:   title, docId, url, summary
//                 error }

function getTextContent(message) {
  if (!message.segments) return message.content || ''
  return message.segments
    .filter(s => s.type === 'text')
    .map(s => s.text)
    .join('')
}

function toApiMessages(messages) {
  return messages.map((msg) => {
    const content = msg.segments ? getTextContent(msg) : (msg.content || '')
    if (!msg.media || msg.media.length === 0) {
      return { role: msg.role, content }
    }
    const parts = []
    if (content) parts.push({ type: 'text', text: content })
    for (const item of msg.media) {
      parts.push({ type: 'image_url', image_url: { url: item.data_url } })
    }
    return { role: msg.role, content: parts }
  })
}

async function streamInto(apiMessages, assistantId, setMessages, setIsStreaming) {
  setIsStreaming(true)

  // Local tracking — must snapshot before each setMessages call so callbacks
  // see the correct value even if React defers the update.
  let insideLex = false

  try {
    for await (const chunk of streamChat(apiMessages)) {
      // Update insideLex BEFORE snapshot so the functional update sees the right value
      if (chunk.type === 'tool_start' && chunk.name === 'lex') insideLex = true
      if (chunk.type === 'tool_result' && chunk.name === 'lex') insideLex = false

      // Snapshot for the closure
      const currentlyInsideLex = insideLex

      setMessages((prev) =>
        prev.map((m) => {
          if (m.id !== assistantId) return m

          // ── thinking ─────────────────────────────────────────────────────
          if (chunk.type === 'thinking') {
            return { ...m, thinking: (m.thinking || '') + chunk.text }
          }

          // ── token ─────────────────────────────────────────────────────────
          if (chunk.type === 'token') {
            if (!currentlyInsideLex) {
              // Append to last main text segment, or create one
              const segs = [...m.segments]
              const last = segs[segs.length - 1]
              if (last && last.type === 'text') {
                segs[segs.length - 1] = { ...last, text: last.text + chunk.text }
              } else {
                segs.push({ type: 'text', text: chunk.text })
              }
              return { ...m, segments: segs }
            } else {
              // Append inside the running lex segment's subSegments
              const segs = [...m.segments]
              const lexIdx = findLastRunningLex(segs)
              if (lexIdx === -1) return m
              const lexSeg = { ...segs[lexIdx] }
              const subs = [...(lexSeg.subSegments || [])]
              const lastSub = subs[subs.length - 1]
              if (lastSub && lastSub.type === 'text') {
                subs[subs.length - 1] = { ...lastSub, text: lastSub.text + chunk.text }
              } else {
                subs.push({ type: 'text', text: chunk.text })
              }
              lexSeg.subSegments = subs
              segs[lexIdx] = lexSeg
              return { ...m, segments: segs }
            }
          }

          // ── tool_start ────────────────────────────────────────────────────
          if (chunk.type === 'tool_start') {
            if (chunk.name === 'lex') {
              const segs = [...m.segments]
              segs.push({
                type: 'tool_call', name: 'lex',
                args: chunk.args, status: 'running',
                summary: null, error: null,
                subSegments: [],
              })
              return { ...m, segments: segs }
            }

            // list_lex_documents or read_lex — nest inside running lex segment
            const segs = [...m.segments]
            const lexIdx = findLastRunningLex(segs)
            if (lexIdx === -1) {
              // No running lex block — create one defensively then nest inside it
              segs.push({
                type: 'tool_call', name: 'lex',
                args: {}, status: 'running',
                summary: null, error: null,
                subSegments: [{ type: 'tool_call', name: chunk.name, args: chunk.args, status: 'running' }],
              })
              return { ...m, segments: segs }
            }
            const lexSeg = { ...segs[lexIdx] }
            const subs = [...(lexSeg.subSegments || [])]
            subs.push({ type: 'tool_call', name: chunk.name, args: chunk.args, status: 'running' })
            lexSeg.subSegments = subs
            segs[lexIdx] = lexSeg
            return { ...m, segments: segs }
          }

          // ── tool_result ───────────────────────────────────────────────────
          if (chunk.type === 'tool_result') {
            if (chunk.name === 'lex') {
              const segs = [...m.segments]
              const lexIdx = findLastRunningLex(segs)
              if (lexIdx !== -1) {
                segs[lexIdx] = {
                  ...segs[lexIdx],
                  status: 'done',
                  summary: chunk.summary,
                  error: chunk.error,
                }
              }
              return { ...m, segments: segs }
            }

            // list_lex_documents or read_lex — update matching sub-segment
            const segs = [...m.segments]
            const lexIdx = findLastRunningLex(segs)
            if (lexIdx === -1) return m
            const lexSeg = { ...segs[lexIdx] }
            const subs = [...(lexSeg.subSegments || [])]
            const subIdx = subs.findLastIndex(
              s => s.type === 'tool_call' && s.name === chunk.name && s.status === 'running'
            )
            if (subIdx !== -1) {
              const extra = chunk.name === 'list_lex_documents'
                ? { totalFound: chunk.total_found, returned: chunk.returned, results: chunk.results }
                : { title: chunk.title, docId: chunk.doc_id, url: chunk.url, summary: chunk.summary }
              subs[subIdx] = { ...subs[subIdx], status: 'done', error: chunk.error, ...extra }
            }
            lexSeg.subSegments = subs
            segs[lexIdx] = lexSeg
            return { ...m, segments: segs }
          }

          return m
        })
      )
    }
  } catch (err) {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === assistantId
          ? { ...m, segments: [{ type: 'text', text: `Error: ${err.message}` }], isError: true }
          : m
      )
    )
  } finally {
    setMessages((prev) =>
      prev.map((m) => (m.id === assistantId ? { ...m, isStreaming: false } : m))
    )
    setIsStreaming(false)
  }
}

function findLastRunningLex(segs) {
  for (let i = segs.length - 1; i >= 0; i--) {
    if (segs[i].type === 'tool_call' && segs[i].name === 'lex' && segs[i].status === 'running') {
      return i
    }
  }
  return -1
}

function makeAssistantMsg(id) {
  return {
    id,
    role: 'assistant',
    segments: [],
    thinking: '',
    media: [],
    isStreaming: true,
    isError: false,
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
      const nextMessages = [...messages, userMsg]
      setMessages([...nextMessages, makeAssistantMsg(assistantId)])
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
      setMessages([...prevMessages, makeAssistantMsg(assistantId)])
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

export { getTextContent }
