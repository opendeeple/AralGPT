import { useState, useCallback, useRef } from 'react'
import { streamEmergencyAudio, streamEmergencyDocument } from '../services/api'
import { applySegmentEvent } from './segmentEvents'

// Single-run analysis state (no message history — one upload, one conclusion).
//
// state.segments uses the same TextSeg | LexCallSeg shape as useChat.js's
// message.segments (see segmentEvents.js), so the same SSE event names
// (token/thinking/tool_start/tool_result with name 'lex'/'search_lex_articles')
// map to a data shape the MessageBubble.jsx-exported renderers
// already understand.

function initialState() {
  return {
    status: 'idle', // idle | uploading | transcribing | extracting | analyzing | done | error
    fileName: '',
    transcript: '',
    extractedText: '',
    segments: [],
    thinking: '',
    articles: [],
    error: null,
  }
}

function applyEvent(state, chunk) {
  switch (chunk.type) {
    case 'transcribe_start':
      return { ...state, status: 'transcribing' }

    case 'transcribe_done':
      return { ...state, status: 'analyzing', transcript: chunk.transcript || '' }

    case 'extract_start':
      return { ...state, status: 'extracting' }

    case 'extract_done':
      return { ...state, status: 'analyzing', extractedText: chunk.text || '' }

    case 'thinking':
      return { ...state, status: 'analyzing', thinking: (state.thinking || '') + chunk.text }

    case 'articles':
      return { ...state, articles: chunk.items || [] }

    case 'error':
      return { ...state, status: 'error', error: chunk.error }

    case 'token':
    case 'tool_start':
    case 'tool_result':
      return { ...state, status: 'analyzing', segments: applySegmentEvent(state.segments, chunk) }

    default:
      return state
  }
}

export function useEmergencyAnalysis() {
  const [state, setState] = useState(initialState())

  const run = useCallback(async (makeStream, fileName) => {
    setState({ ...initialState(), status: 'uploading', fileName: fileName || '' })
    try {
      for await (const chunk of makeStream()) {
        setState((prev) => applyEvent(prev, chunk))
      }
      setState((prev) => ({ ...prev, status: 'done' }))
    } catch (err) {
      setState((prev) => ({ ...prev, status: 'error', error: err.message }))
    }
  }, [])

  const lastRunRef = useRef(null)
  const lastFileNameRef = useRef('')

  const runAudioAnalysis = useCallback(
    (file) => {
      lastRunRef.current = () => streamEmergencyAudio(file)
      lastFileNameRef.current = file.name
      return run(lastRunRef.current, file.name)
    },
    [run]
  )

  const runDocumentAnalysis = useCallback(
    (file, audioContext) => {
      lastRunRef.current = () => streamEmergencyDocument(file, audioContext)
      lastFileNameRef.current = file.name
      return run(lastRunRef.current, file.name)
    },
    [run]
  )

  const retry = useCallback(() => {
    if (lastRunRef.current) run(lastRunRef.current, lastFileNameRef.current)
  }, [run])

  const reset = useCallback(() => {
    lastRunRef.current = null
    lastFileNameRef.current = ''
    setState(initialState())
  }, [])

  const getConclusionText = useCallback(
    () => state.segments.filter((s) => s.type === 'text').map((s) => s.text).join(''),
    [state.segments]
  )

  const hasConclusion = state.segments.some((s) => s.type === 'text' && s.text.trim())

  return { ...state, hasConclusion, runAudioAnalysis, runDocumentAnalysis, retry, reset, getConclusionText }
}
