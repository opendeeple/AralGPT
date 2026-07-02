// Shared SSE segment-reducer logic for agent streams (used by useChat.ts and
// useEmergencyAnalysis.ts). Both consume the same event shapes from the
// backend (token/thinking/tool_start/tool_result with name
// 'lex'/'search_lex_articles') into the same `segments`/
// `subSegments` tree that MessageBubble.jsx's renderers understand.
//
// segments: Array of TextSeg | LexCallSeg
//   TextSeg:    { type: 'text', text }
//   LexCallSeg: { type: 'tool_call', name: 'lex', args, status: 'running'|'done',
//                 summary, error,
//                 subSegments: Array of TextSeg | SubCallSeg }
//   SubCallSeg: { type: 'tool_call', name: 'search_lex_articles', args, status,
//                 -- done: totalFound, returned, results (RAG article hits)
//                 error }

import type { Segment, LexCallSeg, SubCallSeg, SSEChunk } from '../types'

export function findLastRunningLex(segs: Segment[]): number {
  for (let i = segs.length - 1; i >= 0; i--) {
    const s = segs[i]
    if (s.type === 'tool_call' && s.name === 'lex' && s.status === 'running') {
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
      const lexIdx = findLastRunningLex(segs)
      if (lexIdx === -1) {
        const last = segs[segs.length - 1]
        if (last && last.type === 'text') {
          segs[segs.length - 1] = { ...last, text: last.text + chunk.text }
        } else {
          segs.push({ type: 'text', text: chunk.text })
        }
      } else {
        // findLastRunningLex only returns indices of LexCallSeg entries
        const lexSeg = { ...(segs[lexIdx] as LexCallSeg) }
        const subs = [...(lexSeg.subSegments || [])]
        const lastSub = subs[subs.length - 1]
        if (lastSub && lastSub.type === 'text') {
          subs[subs.length - 1] = { ...lastSub, text: lastSub.text + chunk.text }
        } else {
          subs.push({ type: 'text', text: chunk.text })
        }
        lexSeg.subSegments = subs
        segs[lexIdx] = lexSeg
      }
      return segs
    }

    case 'tool_start': {
      const segs = [...segments]
      if (chunk.name === 'lex') {
        segs.push({
          type: 'tool_call', name: 'lex',
          args: chunk.args, status: 'running',
          summary: null, error: null,
          subSegments: [],
        })
        return segs
      }
      const lexIdx = findLastRunningLex(segs)
      if (lexIdx === -1) {
        // No running lex block — create one defensively then nest inside it
        segs.push({
          type: 'tool_call', name: 'lex',
          args: {}, status: 'running',
          summary: null, error: null,
          subSegments: [{ type: 'tool_call', name: chunk.name, args: chunk.args, status: 'running' }],
        })
        return segs
      }
      const lexSeg = { ...(segs[lexIdx] as LexCallSeg) }
      const subs = [...(lexSeg.subSegments || [])]
      subs.push({ type: 'tool_call', name: chunk.name, args: chunk.args, status: 'running' })
      lexSeg.subSegments = subs
      segs[lexIdx] = lexSeg
      return segs
    }

    case 'tool_result': {
      const segs = [...segments]
      if (chunk.name === 'lex') {
        const lexIdx = findLastRunningLex(segs)
        if (lexIdx !== -1) {
          segs[lexIdx] = {
            ...(segs[lexIdx] as LexCallSeg),
            status: 'done',
            summary: chunk.summary as string,
            error: chunk.error as string | null,
          }
        }
        return segs
      }
      const lexIdx = findLastRunningLex(segs)
      if (lexIdx === -1) return segs
      const lexSeg = { ...(segs[lexIdx] as LexCallSeg) }
      const subs = [...(lexSeg.subSegments || [])]
      const subIdx = subs.findLastIndex(
        s => s.type === 'tool_call' && s.name === chunk.name && s.status === 'running'
      )
      if (subIdx !== -1) {
        const extra = (chunk.name === 'list_lex_documents' || chunk.name === 'search_lex_articles')
          ? { totalFound: chunk.total_found, returned: chunk.returned, results: chunk.results, dateFilter: chunk.date_filter }
          : { title: chunk.title, docId: chunk.doc_id, url: chunk.url, summary: chunk.summary }
        subs[subIdx] = { ...(subs[subIdx] as SubCallSeg), status: 'done', error: chunk.error, ...extra }
      }
      lexSeg.subSegments = subs
      segs[lexIdx] = lexSeg
      return segs
    }

    default:
      return segments
  }
}
