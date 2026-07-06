import type { DocumentDetail, DocumentSummary, SearchResponse, StatsResponse } from '../types'

async function getJSON<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`So'rov bajarilmadi (${res.status})`)
  return res.json()
}

export function getStats(): Promise<StatsResponse> {
  return getJSON('/api/stats')
}

export function getDocuments(): Promise<DocumentSummary[]> {
  return getJSON('/api/documents')
}

export function getDocument(docId: string): Promise<DocumentDetail> {
  return getJSON(`/api/documents/${encodeURIComponent(docId)}`)
}

export function searchDocuments(q: string, k = 12, date?: string): Promise<SearchResponse> {
  const params = new URLSearchParams({ q, k: String(k) })
  if (date) params.set('date', date)
  return getJSON(`/api/search?${params}`)
}

export async function deleteDocument(docId: string): Promise<{ deleted: string }> {
  const res = await fetch(`/api/documents/${encodeURIComponent(docId)}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(`Hujjat o'chirilmadi (${res.status})`)
  return res.json()
}
