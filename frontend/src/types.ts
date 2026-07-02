// Shared wire/state types for the AralGPT frontend.
// The SSE chunk union and segment tree mirror the backend contract
// (backend/agents/lex_agent.py, tool_loop.py, main_agent.py).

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
  // lex terminal result
  summary?: string
  // search_lex_articles result
  total_found?: number
  returned?: number
  results?: SearchResult[]
  date_filter?: string | null
  // doc-read shaped result (legacy)
  title?: string
  doc_id?: string
  url?: string
}

export interface ErrorChunk {
  type: 'error'
  error: string
}

export interface ArticlesChunk {
  type: 'articles'
  items: string[]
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

export type SSEChunk =
  | TokenChunk
  | ThinkingChunk
  | ToolStartChunk
  | ToolResultChunk
  | ErrorChunk
  | ArticlesChunk
  | TranscribeStartChunk
  | TranscribeDoneChunk
  | ExtractStartChunk
  | ExtractDoneChunk

// ── Segment tree (hooks/segmentEvents.ts reducer state) ──────────────────────

export interface TextSeg {
  type: 'text'
  text: string
}

export type SegStatus = 'running' | 'done'

/** Nested sub-tool call inside a lex block (search_lex_articles etc.) */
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

export interface LexCallSeg {
  type: 'tool_call'
  name: 'lex'
  args: Record<string, unknown>
  status: SegStatus
  summary: string | null
  error: string | null
  subSegments: (TextSeg | SubCallSeg)[]
}

export type Segment = TextSeg | LexCallSeg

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
  articles: string[]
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
  segments: Segment[]
  thinking: string
  articles: string[]
  error: string | null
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
