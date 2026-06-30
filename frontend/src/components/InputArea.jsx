import { useState, useRef, useEffect } from 'react'
import { Send } from 'lucide-react'
import FileUpload from './FileUpload'
import MediaPreview from './MediaPreview'

export default function InputArea({ onSend, isStreaming, media, isUploading, onFile, onRemoveMedia, editText, onEditConsumed }) {
  const [text, setText] = useState('')
  const inputRef = useRef(null)

  useEffect(() => {
    if (editText) {
      setText(editText)
      onEditConsumed?.()
      setTimeout(() => inputRef.current?.focus(), 0)
    }
  }, [editText])

  function handleSubmit(e) {
    e?.preventDefault()
    const trimmed = text.trim()
    if ((!trimmed && media.length === 0) || isStreaming) return
    onSend(trimmed, media)
    setText('')
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  function handleDrop(e) {
    e.preventDefault()
    const file = e.dataTransfer.files?.[0]
    if (file) onFile(file)
  }

  const canSend = !isStreaming && !isUploading && (text.trim().length > 0 || media.length > 0)

  return (
    <div
      className="input-wrap"
      onDragOver={(e) => e.preventDefault()}
      onDrop={handleDrop}
    >
      <MediaPreview media={media} onRemove={onRemoveMedia} />
      <div className="input-pill">
        <FileUpload onFile={onFile} disabled={isUploading || isStreaming} />
        <textarea
          ref={inputRef}
          className="text-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={isUploading ? 'Uploading…' : 'Ask anything…'}
          rows={1}
        />
        <button
          type="button"
          className="send-btn"
          onClick={handleSubmit}
          disabled={!canSend}
        >
          {isStreaming
            ? <span className="spinner" />
            : <Send size={14} />
          }
        </button>
      </div>
    </div>
  )
}
