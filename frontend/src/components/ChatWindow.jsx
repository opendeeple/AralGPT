import { useEffect, useRef } from 'react'
import MessageBubble from './MessageBubble'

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

export default function ChatWindow({ messages, onRetry, onEdit, onExampleClick }) {
  const scrollRef = useRef(null)
  const isAtBottom = useRef(true)

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const onScroll = () => {
      isAtBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60
    }
    el.addEventListener('scroll', onScroll, { passive: true })
    return () => el.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const el = scrollRef.current
    if (el && isAtBottom.current) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [messages])

  return (
    <div className="chat-window" ref={scrollRef} role="log" aria-label="Suhbat xabarlari">
      {messages.length === 0 && (
        <div className="empty-state">
          <p className="empty-hint">Qonuniy savolingizni yozing yoki namunadan boshlang</p>
          <div className="example-grid">
            {EXAMPLES.map((ex, i) => (
              <button
                key={i}
                className="example-card"
                onClick={() => onExampleClick?.(ex.prompt)}
              >
                <span className="example-title">{ex.title}</span>
                <span className="example-prompt">{ex.prompt}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      {messages.map((msg) => (
        <MessageBubble key={msg.id} message={msg} onRetry={onRetry} onEdit={onEdit} />
      ))}
    </div>
  )
}
