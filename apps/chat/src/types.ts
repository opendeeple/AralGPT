// Shared wire/state types for the AralGPT frontend.
// The SSE chunk union and segment tree mirror the backend contract
// (backend/models/base/base_model.py, rag/rag.py).

// ── Media ────────────────────────────────────────────────────────────────────

export interface Media {
  data_url: string
  filename: string
  _id: string
}

// ── search_lex_articles result rows (backend lex_agent._result_row) ──────────

export interface SearchResult {
  doc_id: string
  title: string
  date: string
  doc_type: string
  reg_num: string
  status: string
  url: string
  score: number
  /** Full article text — shown in the doc panel when the row is clicked */
  summary: string
  doc_title: string
  article: string
  article_title: string
}

// ── SSE chunks (services/api.ts normalizes every stream to this union) ───────

export interface TokenChunk {
  type: 'token'
  text: string
}

export interface ThinkingChunk {
  type: 'thinking'
  text: string
}

export interface ToolStartChunk {
  type: 'tool_start'
  name: string
  args: Record<string, unknown>
}

export interface ToolResultChunk {
  type: 'tool_result'
  name: string
  error?: string | null
  // lex / search_lex_articles result
  total_found?: number
  returned?: number
  results?: SearchResult[]
  date_filter?: string | null
  // doc-read shaped result (legacy)
  title?: string
  doc_id?: string
  url?: string
  summary?: string
}

export interface ErrorChunk {
  type: 'error'
  error: string
}

export interface TranscribeStartChunk {
  type: 'transcribe_start'
}

export interface TranscribeDoneChunk {
  type: 'transcribe_done'
  transcript: string
}

export interface ExtractStartChunk {
  type: 'extract_start'
}

export interface ExtractDoneChunk {
  type: 'extract_done'
  text: string
}

export interface ExtractProgressChunk {
  type: 'extract_progress'
  page: number
  total: number
}

// ── EmergencyAI Step 2 structured conclusion (schemas.DocumentConclusion) ────

export interface LegalBasisItem {
  document_title: string
  article: string
  explanation: string
}

export interface DocumentConclusion {
  factual_recap: string
  judgment: 'justified' | 'knowledge_gap' | 'concealment_suspected'
  judgment_reasoning: string
  offense_likelihood_percent: number
  legal_basis: LegalBasisItem[]
  missing_investigative_steps: string[]
}

export interface ResultChunk {
  type: 'result'
  data: DocumentConclusion
}

export type SSEChunk =
  | TokenChunk
  | ThinkingChunk
  | ToolStartChunk
  | ToolResultChunk
  | ErrorChunk
  | TranscribeStartChunk
  | TranscribeDoneChunk
  | ExtractStartChunk
  | ExtractProgressChunk
  | ExtractDoneChunk
  | ResultChunk

// ── Segment tree (hooks/segmentEvents.ts reducer state) ──────────────────────

export interface TextSeg {
  type: 'text'
  text: string
}

export type SegStatus = 'running' | 'done'

/** A tool call (lex, legacy search_lex_articles/list_lex_documents, etc.) */
export interface SubCallSeg {
  type: 'tool_call'
  name: string
  args: Record<string, unknown>
  status: SegStatus
  error?: string | null
  // list/search shaped results
  totalFound?: number
  returned?: number
  results?: SearchResult[]
  dateFilter?: string | null
  // doc-read shaped results (legacy)
  title?: string
  docId?: string
  url?: string
  summary?: string
}

export type Segment = TextSeg | SubCallSeg

// ── Chat messages (hooks/useChat.ts) ─────────────────────────────────────────

export interface UserMsg {
  id: string
  role: 'user'
  content: string
  media: Media[]
  createdAt: number
}

export interface AssistantMsg {
  id: string
  role: 'assistant'
  segments: Segment[]
  thinking: string
  media: Media[]
  isStreaming: boolean
  isError: boolean
  createdAt: number
}

export type ChatMessage = UserMsg | AssistantMsg

/** OpenAI-style message sent to POST /api/chat */
export interface ApiContentText {
  type: 'text'
  text: string
}

export interface ApiContentImage {
  type: 'image_url'
  image_url: { url: string }
}

export interface ApiMessage {
  role: 'user' | 'assistant'
  content: string | (ApiContentText | ApiContentImage)[]
}

// ── EmergencyAI (hooks/useEmergencyAnalysis.ts) ──────────────────────────────

export type EmergencyStatus =
  | 'idle'
  | 'uploading'
  | 'transcribing'
  | 'extracting'
  | 'analyzing'
  | 'done'
  | 'error'

export interface EmergencyState {
  status: EmergencyStatus
  fileName: string
  transcript: string
  extractedText: string
  extractProgress: { page: number; total: number } | null
  segments: Segment[]
  thinking: string
  error: string | null
  result: DocumentConclusion | null
}

// ── Side panel (components/SearchSheet.tsx + pages/ChatAI.tsx) ───────────────

export interface SearchPanelState {
  type: 'search'
  query: string
  results: SearchResult[]
  _id: number
}

export interface DocPanelState {
  type: 'doc'
  doc_id: string
  title: string
  summary?: string
  _id: number
}

export type PanelState = SearchPanelState | DocPanelState

// ── Cross-component window event bus ─────────────────────────────────────────

declare global {
  interface WindowEventMap {
    'open-search-sheet': CustomEvent<{ query: string; results: SearchResult[] }>
    'open-doc-panel': CustomEvent<{ doc_id: string; title: string; summary?: string }>
  }
}
