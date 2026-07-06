import type { ApiMessage, Media, SSEChunk } from '../types'

async function* parseSSEBody(response: Response): AsyncGenerator<SSEChunk> {
  if (!response.body) throw new Error("So'rov javobi bo'sh")

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''

    for (const line of lines) {
      if (!line.startsWith('data: ')) continue
      const payload = line.slice(6).trim()
      if (payload === '[DONE]') return
      try {
        const parsed = JSON.parse(payload) as Partial<SSEChunk> & { error?: string; text?: string }
        // Only throw on fatal top-level errors (no type), not on tool_result errors
        if (parsed.error && !parsed.type) throw new Error(parsed.error)
        if (parsed.type === 'error') throw new Error(parsed.error)
        if (parsed.type) {
          yield parsed as SSEChunk
        } else if (parsed.text) {
          yield { type: 'token', text: parsed.text }
        }
      } catch (e) {
        if (e instanceof SyntaxError) continue
        throw e
      }
    }
  }
}

export async function* streamChat(messages: ApiMessage[]): AsyncGenerator<SSEChunk> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages }),
  })

  if (!response.ok) {
    throw new Error(`So'rov bajarilmadi (${response.status})`)
  }

  yield* parseSSEBody(response)
}

export async function uploadFile(file: File): Promise<Omit<Media, '_id'>> {
  const formData = new FormData()
  formData.append('file', file)
  const res = await fetch('/api/upload', { method: 'POST', body: formData })
  if (!res.ok) throw new Error(`Fayl yuklanmadi (${res.status})`)
  return res.json()
}

async function* streamMultipartSSE(url: string, formData: FormData): AsyncGenerator<SSEChunk> {
  const response = await fetch(url, { method: 'POST', body: formData })

  if (!response.ok) {
    throw new Error(`So'rov bajarilmadi (${response.status})`)
  }

  yield* parseSSEBody(response)
}

export async function* streamEmergencyAudio(file: File): AsyncGenerator<SSEChunk> {
  const formData = new FormData()
  formData.append('file', file)
  yield* streamMultipartSSE('/api/emergency/audio-analyze', formData)
}

export async function* streamEmergencyDocument(
  file: File,
  audioContext?: { transcript?: string; conclusion?: string } | null,
): AsyncGenerator<SSEChunk> {
  const formData = new FormData()
  formData.append('file', file)
  if (audioContext) {
    formData.append('audio_context', JSON.stringify(audioContext))
  }
  yield* streamMultipartSSE('/api/emergency/document-analyze', formData)
}
