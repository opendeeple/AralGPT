// Shared SSE segment-reducer logic for agent streams (used by useChat.ts and
// useEmergencyAnalysis.ts). Both consume the same event shapes from the
// backend (token/thinking/tool_start/tool_result with name 'lex' carrying
// search-shaped results directly — no separate synthesis sub-agent, so there
// is no nested sub-call level) into the same flat `segments` tree that
// MessageBubble.tsx's renderers understand.
//
// segments: Array of TextSeg | SubCallSeg
//   TextSeg:    { type: 'text', text }
//   SubCallSeg: { type: 'tool_call', name: 'lex', args, status: 'running'|'done',
//                 -- done: totalFound, returned, results (RAG article hits), dateFilter
//                 error }

import type { Segment, SubCallSeg, SSEChunk } from '../types'

export function findLastRunningToolCall(segs: Segment[]): number {
  for (let i = segs.length - 1; i >= 0; i--) {
    const s = segs[i]
    if (s.type === 'tool_call' && s.status === 'running') {
      return i
    }
  }
  return -1
}

// Applies a token/tool_start/tool_result chunk to a segments array, returning
// a new array. Unrecognized chunk types are returned unchanged.
export function applySegmentEvent(segments: Segment[], chunk: SSEChunk): Segment[] {
  switch (chunk.type) {
    case 'token': {
      const segs = [...segments]
      const last = segs[segs.length - 1]
      if (last && last.type === 'text') {
        segs[segs.length - 1] = { ...last, text: last.text + chunk.text }
      } else {
        segs.push({ type: 'text', text: chunk.text })
      }
      return segs
    }

    case 'tool_start': {
      const segs = [...segments]
      segs.push({
        type: 'tool_call', name: chunk.name,
        args: chunk.args, status: 'running',
      })
      return segs
    }

    case 'tool_result': {
      const segs = [...segments]
      const idx = segs.findLastIndex(
        s => s.type === 'tool_call' && s.name === chunk.name && s.status === 'running'
      )
      if (idx === -1) return segs
      const isSearch = chunk.name === 'lex' || chunk.name === 'list_lex_documents' || chunk.name === 'search_lex_articles'
      const extra = isSearch
        ? { totalFound: chunk.total_found, returned: chunk.returned, results: chunk.results, dateFilter: chunk.date_filter }
        : { title: chunk.title, docId: chunk.doc_id, url: chunk.url, summary: chunk.summary }
      segs[idx] = { ...(segs[idx] as SubCallSeg), status: 'done', error: chunk.error, ...extra }
      return segs
    }

    default:
      return segments
  }
}
