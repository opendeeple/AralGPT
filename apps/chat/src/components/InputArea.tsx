import { useState, useRef, useEffect, type DragEvent, type FormEvent, type KeyboardEvent } from 'react'
import { Send } from 'lucide-react'
import { Textarea } from '@/components/ui/textarea'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import FileUpload from './FileUpload'
import MediaPreview from './MediaPreview'

import type { Media } from '../types'

interface InputAreaProps {
  onSend: (text: string, media: Media[]) => void
  isStreaming: boolean
  media: Media[]
  isUploading: boolean
  onFile: (file: File) => void
  onRemoveMedia: (id: string) => void
  editText?: string | null
  onEditConsumed?: () => void
  uploadError?: string | null
  onClearUploadError?: () => void
}

export default function InputArea({
  onSend, isStreaming, media, isUploading, onFile, onRemoveMedia,
  editText, onEditConsumed, uploadError, onClearUploadError,
}: InputAreaProps) {
  const [text, setText] = useState('')
  const [isDragActive, setIsDragActive] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (editText) {
      setText(editText)
      onEditConsumed?.()
      setTimeout(() => inputRef.current?.focus(), 0)
    }
  }, [editText, onEditConsumed])

  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 128) + 'px'
  }, [text])

  function handleSubmit(e?: FormEvent) {
    e?.preventDefault()
    const trimmed = text.trim()
    if ((!trimmed && media.length === 0) || isStreaming) return
    onSend(trimmed, media)
    setText('')
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  function handleDragEnter(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setIsDragActive(true)
  }

  function handleDragLeave(e: DragEvent<HTMLDivElement>) {
    if (!(e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget))) setIsDragActive(false)
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setIsDragActive(false)
    const file = e.dataTransfer.files?.[0]
    if (file) onFile(file)
  }

  const canSend = !isStreaming && !isUploading && (text.trim().length > 0 || media.length > 0)

  return (
    <div
      className="mx-auto w-full max-w-3xl"
      onDragOver={(e) => e.preventDefault()}
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <MediaPreview media={media} onRemove={onRemoveMedia} />
      {uploadError && (
        <p className="flex items-center justify-between gap-2 px-2 py-1 text-xs text-destructive" role="alert">
          {uploadError}
          <button onClick={onClearUploadError} aria-label="Xatoni yopish" className="px-1 text-base leading-none">
            &times;
          </button>
        </p>
      )}
      <div
        className={cn(
          'flex items-center gap-2 rounded-full border bg-muted px-4 py-2 transition-all focus-within:ring-2 focus-within:ring-ring',
          isDragActive && 'border-primary bg-primary/5'
        )}
      >
        <FileUpload onFile={onFile} disabled={isUploading || isStreaming} />
        <Textarea
          ref={inputRef}
          className="max-h-32 min-h-0 flex-1 resize-none overflow-y-auto border-none bg-transparent px-0 py-0 text-sm shadow-none outline-none focus-visible:ring-0 dark:bg-transparent"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={isUploading ? 'Yuklanmoqda…' : 'Savol bering…'}
          rows={1}
        />
        <Button
          type="button"
          size="icon"
          className="size-8 shrink-0 rounded-full"
          onClick={handleSubmit}
          disabled={!canSend}
        >
          {isStreaming
            ? <span className="size-3.5 animate-spin rounded-full border-[1.5px] border-current border-t-transparent" />
            : <Send size={14} />
          }
        </Button>
      </div>
    </div>
  )
}
