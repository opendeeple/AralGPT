import { useState, useCallback } from 'react'
import { uploadFile } from '../services/api'
import { toastError } from '../lib/toast'
import type { Media } from '../types'

export function useFileUpload() {
  const [media, setMedia] = useState<Media[]>([])
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const addFile = useCallback(async (file: File) => {
    setIsUploading(true)
    setError(null)
    try {
      const result = await uploadFile(file)
      setMedia((prev) => [...prev, { ...result, _id: crypto.randomUUID() }])
    } catch (err) {
      setError((err as Error).message)
      toastError((err as Error).message)
    } finally {
      setIsUploading(false)
    }
  }, [])

  const removeMedia = useCallback((id: string) => {
    setMedia((prev) => prev.filter((item) => item._id !== id))
  }, [])

  const clearMedia = useCallback(() => setMedia([]), [])

  const clearError = useCallback(() => setError(null), [])

  return { media, isUploading, error, addFile, removeMedia, clearMedia, clearError }
}
