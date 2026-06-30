import { useState, useCallback } from 'react'
import { uploadFile } from '../services/api'

export function useFileUpload() {
  const [media, setMedia] = useState([])
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState(null)

  const addFile = useCallback(async (file) => {
    setIsUploading(true)
    setError(null)
    try {
      const result = await uploadFile(file)
      setMedia((prev) => [...prev, result])
    } catch (err) {
      setError(err.message)
    } finally {
      setIsUploading(false)
    }
  }, [])

  const removeMedia = useCallback((index) => {
    setMedia((prev) => prev.filter((_, i) => i !== index))
  }, [])

  const clearMedia = useCallback(() => setMedia([]), [])

  return { media, isUploading, error, addFile, removeMedia, clearMedia }
}
