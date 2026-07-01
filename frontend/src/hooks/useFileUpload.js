import { useState, useCallback } from 'react'
import { uploadFile } from '../services/api'
import { toastError } from '../lib/toast'

export function useFileUpload() {
  const [media, setMedia] = useState([])
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState(null)

  const addFile = useCallback(async (file) => {
    setIsUploading(true)
    setError(null)
    try {
      const result = await uploadFile(file)
      setMedia((prev) => [...prev, { ...result, _id: crypto.randomUUID() }])
    } catch (err) {
      setError(err.message)
      toastError(err.message)
    } finally {
      setIsUploading(false)
    }
  }, [])

  const removeMedia = useCallback((id) => {
    setMedia((prev) => prev.filter((item) => item._id !== id))
  }, [])

  const clearMedia = useCallback(() => setMedia([]), [])

  const clearError = useCallback(() => setError(null), [])

  return { media, isUploading, error, addFile, removeMedia, clearMedia, clearError }
}
