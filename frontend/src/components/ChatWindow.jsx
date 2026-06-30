import { useEffect, useRef } from 'react'
import MessageBubble from './MessageBubble'

export default function ChatWindow({ messages, onRetry, onEdit }) {
  const scrollRef = useRef(null)

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [messages])

  return (
    <div className="chat-window" ref={scrollRef}>
      {messages.length === 0 && (
        <div className="empty-state">
          <p>Type a message or attach an image / video to get started.</p>
        </div>
      )}
      {messages.map((msg) => (
        <MessageBubble key={msg.id} message={msg} onRetry={onRetry} onEdit={onEdit} />
      ))}
    </div>
  )
}
