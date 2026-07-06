import { useState, useCallback, useRef } from 'react'
import { streamEmergencyAudio, streamEmergencyDocument } from '../services/api'
import { applySegmentEvent } from './segmentEvents'
import type { EmergencyState, SSEChunk, TextSeg } from '../types'

// Single-run analysis state (no message history — one upload, one conclusion).
//
// state.segments uses the same TextSeg | SubCallSeg shape as useChat.ts's
// message.segments (see segmentEvents.ts), so the same SSE event names
// (token/thinking/tool_start/tool_result with name 'lex') map to a data
// shape the MessageBubble.tsx-exported renderers already understand.

type MakeStream = () => AsyncGenerator<SSEChunk>

function initialState(): EmergencyState {
  return {
    status: 'idle', // idle | uploading | transcribing | extracting | analyzing | done | error
    fileName: '',
    transcript: '',
    extractedText: '',
    extractProgress: null,
    segments: [],
    thinking: '',
    error: null,
    result: null,
  }
}

function applyEvent(state: EmergencyState, chunk: SSEChunk): EmergencyState {
  switch (chunk.type) {
    case 'transcribe_start':
      return { ...state, status: 'transcribing' }

    case 'transcribe_done':
      return { ...state, status: 'analyzing', transcript: chunk.transcript || '' }

    case 'extract_start':
      return { ...state, status: 'extracting' }

    case 'extract_progress':
      return { ...state, status: 'extracting', extractProgress: { page: chunk.page, total: chunk.total } }

    case 'extract_done':
      return { ...state, status: 'analyzing', extractedText: chunk.text || '' }

    case 'thinking':
      return { ...state, status: 'analyzing', thinking: (state.thinking || '') + chunk.text }

    case 'error':
      return { ...state, status: 'error', error: chunk.error }

    case 'result':
      return { ...state, status: 'analyzing', result: chunk.data }

    case 'token':
    case 'tool_start':
    case 'tool_result':
      return { ...state, status: 'analyzing', segments: applySegmentEvent(state.segments, chunk) }

    default:
      return state
  }
}

export function useEmergencyAnalysis() {
  const [state, setState] = useState<EmergencyState>(initialState())

  const run = useCallback(async (makeStream: MakeStream, fileName: string) => {
    setState({ ...initialState(), status: 'uploading', fileName: fileName || '' })
    try {
      for await (const chunk of makeStream()) {
        setState((prev) => applyEvent(prev, chunk))
      }
      setState((prev) => ({ ...prev, status: 'done' }))
    } catch (err) {
      setState((prev) => ({ ...prev, status: 'error', error: (err as Error).message }))
    }
  }, [])

  const lastRunRef = useRef<MakeStream | null>(null)
  const lastFileNameRef = useRef('')

  const runAudioAnalysis = useCallback(
    (file: File) => {
      lastRunRef.current = () => streamEmergencyAudio(file)
      lastFileNameRef.current = file.name
      return run(lastRunRef.current, file.name)
    },
    [run]
  )

  const runDocumentAnalysis = useCallback(
    (file: File, audioContext?: { transcript?: string; conclusion?: string } | null) => {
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
    () => state.segments.filter((s): s is TextSeg => s.type === 'text').map((s) => s.text).join(''),
    [state.segments]
  )

  const hasConclusion = !!state.result || state.segments.some((s) => s.type === 'text' && s.text.trim())

  return { ...state, hasConclusion, runAudioAnalysis, runDocumentAnalysis, retry, reset, getConclusionText }
}
