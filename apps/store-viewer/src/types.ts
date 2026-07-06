export interface CategoryCount {
  name: string
  count: number
}

export interface StatsResponse {
  doc_count: number
  chunk_count: number
  categories: CategoryCount[]
  disk_bytes: number
}

export interface DocumentSummary {
  doc_id: string
  doc_title: string
  category: string
  validity: string
  status: string
  chunk_count: number
}

export interface ChunkOut {
  chunk_id: string
  article: string
  article_title: string
  chapter: string
  text: string
}

export interface DocumentDetail {
  doc_id: string
  doc_title: string
  url: string
  chunk_count: number
  chunks: ChunkOut[]
}

export interface SearchHit {
  id: string
  score: number
  text: string
  doc_id: string
  doc_title: string
  article: string
  article_title: string
  chapter: string
  url: string
  date_from: string
  date_to: string
  validity: string
  status: string
  doc_type: string
}

export interface SearchResponse {
  query: string
  threshold: number
  hits: SearchHit[]
}
