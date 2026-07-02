import { useEffect, useRef, useState } from 'react'
import { ArrowDown } from 'lucide-react'
import MessageBubble from './MessageBubble'
import { Button } from '@/components/ui/button'

const EXAMPLES = [
  {
    title: "Mehnat ta'tili",
    prompt: "Mehnat ta'tilining minimal muddati necha kun?",
  },
  {
    title: "Pora jazosi",
    prompt: "Jinoyat kodeksi bo'yicha pora olish jazosi qanday?",
  },
  {
    title: "Mulk huquqi",
    prompt: "Konstitutsiyada mulk huquqi qanday belgilangan?",
  },
  {
    title: "Mehnat shartnomasi",
    prompt: "Mehnat shartnomasini bekor qilish tartibi qanday?",
  },
]

import type { ChatMessage } from '../types'

interface ChatWindowProps {
  messages: ChatMessage[]
  onRetry?: (id: string) => void
  onEdit?: (id: string) => void
  onExampleClick?: (prompt: string) => void
}

export default function ChatWindow({ messages, onRetry, onEdit, onExampleClick }: ChatWindowProps) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const isAtBottom = useRef(true)
  const [showScrollButton, setShowScrollButton] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const wasStreamingRef = useRef(false)

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const onScroll = () => {
      const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 60
      isAtBottom.current = atBottom
      setShowScrollButton(!atBottom)
    }
    el.addEventListener('scroll', onScroll, { passive: true })
    return () => el.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const el = scrollRef.current
    if (el && isAtBottom.current) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    const last = messages[messages.length - 1]
    const streaming = last?.role === 'assistant' && last.isStreaming
    if (wasStreamingRef.current && !streaming) {
      setAnnouncement(last?.role === 'assistant' && last.isError ? 'Xatolik yuz berdi' : 'Javob tayyor')
    }
    wasStreamingRef.current = Boolean(streaming)
  }, [messages])

  function scrollToBottom() {
    isAtBottom.current = true
    setShowScrollButton(false)
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }

  return (
    <div className="relative flex flex-1 flex-col overflow-hidden">
      <div
        className="flex flex-1 flex-col gap-4 overflow-y-auto py-6 [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-border [&::-webkit-scrollbar-track]:bg-transparent [&::-webkit-scrollbar]:w-1"
        ref={scrollRef}
        role="log"
        aria-label="Suhbat xabarlari"
      >
        {messages.length === 0 && (
          <div className="flex min-h-75 flex-1 flex-col items-center justify-center gap-4 p-6 text-center text-muted-foreground">
            <p className="text-[0.8125rem] text-muted-foreground">
              Qonuniy savolingizni yozing yoki namunadan boshlang
            </p>
            <div className="grid w-full max-w-lg grid-cols-1 gap-2 sm:grid-cols-2">
              {EXAMPLES.map((ex, i) => (
                <button
                  key={i}
                  className="flex flex-col gap-1 rounded-xl border bg-card p-3.5 text-left ring-1 ring-foreground/10 transition-colors hover:border-lex/60"
                  onClick={() => onExampleClick?.(ex.prompt)}
                >
                  <span className="text-[0.8125rem] font-medium text-foreground">{ex.title}</span>
                  <span className="text-xs leading-tight text-muted-foreground">{ex.prompt}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} onRetry={onRetry} onEdit={onEdit} />
        ))}
      </div>

      {showScrollButton && (
        <Button
          variant="secondary"
          size="icon-sm"
          aria-label="Pastga tushish"
          className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full shadow-md"
          onClick={scrollToBottom}
        >
          <ArrowDown size={16} />
        </Button>
      )}

      <div aria-live="polite" role="status" className="sr-only">{announcement}</div>
    </div>
  )
}
