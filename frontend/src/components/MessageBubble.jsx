import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkBreaks from 'remark-breaks'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { Code2, Copy, Check, Volume2, Square, RefreshCw, Pencil, Search, FileText, Loader } from 'lucide-react'

const LANG_DISPLAY = {
  js: 'JavaScript', javascript: 'JavaScript',
  ts: 'TypeScript', typescript: 'TypeScript',
  py: 'Python', python: 'Python',
  sh: 'Shell', bash: 'Shell', shell: 'Shell',
  json: 'JSON', html: 'HTML', css: 'CSS', sql: 'SQL',
  jsx: 'JSX', tsx: 'TSX', go: 'Go', rust: 'Rust',
  java: 'Java', cpp: 'C++', c: 'C', rb: 'Ruby', ruby: 'Ruby',
  yaml: 'YAML', yml: 'YAML', xml: 'XML', md: 'Markdown',
}

// Strip all background colors from the theme so our .code-block background shows through
const CODE_STYLE = Object.fromEntries(
  Object.entries(oneDark).map(([key, val]) => [
    key,
    typeof val === 'object' && val !== null
      ? { ...val, background: 'transparent', backgroundColor: 'transparent' }
      : val,
  ])
)

function stripMarkdown(text) {
  return text
    .replace(/```[\s\S]*?```/g, '')       // remove code blocks entirely
    .replace(/`[^`]+`/g, '')              // remove inline code
    .replace(/#{1,6}\s/g, '')             // headings
    .replace(/\*\*(.+?)\*\*/g, '$1')      // bold
    .replace(/\*(.+?)\*/g, '$1')          // italic
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1') // links
    .replace(/^[-*+]\s/gm, '')            // list bullets
    .replace(/^\d+\.\s/gm, '')            // numbered lists
    .trim()
}

function CodeBlock({ language, children }) {
  const [copied, setCopied] = useState(false)
  const code = String(children).replace(/\n$/, '')
  const langKey = (language || '').toLowerCase()
  const langDisplay = LANG_DISPLAY[langKey]
    || (langKey ? langKey.charAt(0).toUpperCase() + langKey.slice(1) : 'Code')

  function copy() {
    navigator.clipboard.writeText(code).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }

  return (
    <div className="code-block">
      <div className="code-header">
        <span className="code-lang">
          <Code2 size={14} className="code-icon" />
          {langDisplay}
        </span>
        <button className="code-copy" onClick={copy} title="Copy code">
          {copied ? <Check size={15} /> : <Copy size={15} />}
        </button>
      </div>
      <SyntaxHighlighter
        style={CODE_STYLE}
        language={langKey || 'text'}
        PreTag="div"
        customStyle={{
          margin: 0,
          padding: 0,
          background: 'transparent',
          fontSize: '0.8125rem',
          fontFamily: 'var(--mono)',
          lineHeight: '1.65',
        }}
        codeTagProps={{ style: { fontFamily: 'var(--mono)', background: 'transparent' } }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  )
}

function ReasoningBlock({ isActive }) {
  const [elapsed, setElapsed] = useState(0)
  const timerRef = useRef(null)

  useEffect(() => {
    if (isActive) {
      setElapsed(0)
      timerRef.current = setInterval(() => setElapsed(s => s + 1), 1000)
    } else {
      clearInterval(timerRef.current)
    }
    return () => clearInterval(timerRef.current)
  }, [isActive])

  if (!isActive) return null

  return (
    <div className="reasoning-block">
      <button className="reasoning-toggle" style={{ cursor: 'default' }}>
        <span className="reasoning-dot active" />
        <span className="reasoning-label">Reasoning…</span>
        <span className="reasoning-timer">{elapsed}s</span>
      </button>
    </div>
  )
}

function MediaGrid({ media }) {
  if (!media || media.length === 0) return null
  return (
    <div className="media-grid">
      {media.map((item, i) => {
        const src = item.type === 'image' ? item.data_url : item.frames?.[0]
        return (
          <div key={i} className="media-thumb">
            <img src={src} alt={item.filename} />
            {item.type === 'video' && (
              <span className="video-badge">&#127916; {item.frame_count}f</span>
            )}
          </div>
        )
      })}
    </div>
  )
}

function SpeakButton({ content }) {
  const [speaking, setSpeaking] = useState(false)

  function toggle() {
    if (!window.speechSynthesis) return
    if (speaking) {
      window.speechSynthesis.cancel()
      setSpeaking(false)
    } else {
      const utter = new SpeechSynthesisUtterance(stripMarkdown(content))
      utter.onend = () => setSpeaking(false)
      utter.onerror = () => setSpeaking(false)
      window.speechSynthesis.cancel()
      window.speechSynthesis.speak(utter)
      setSpeaking(true)
    }
  }

  return (
    <button
      className={`speak-btn${speaking ? ' speaking' : ''}`}
      onClick={toggle}
      title={speaking ? 'Stop' : 'Read aloud'}
    >
      {speaking ? <Square size={13} /> : <Volume2 size={16} />}
    </button>
  )
}

function ToolCallItem({ tc }) {
  const Icon = tc.name === 'search_lex_uz' ? Search : FileText
  const isRunning = tc.status === 'running'
  const isSearchDone = tc.name === 'search_lex_uz' && tc.status === 'done' && tc.results?.length > 0
  const isDocDone = tc.name === 'read_lex_uz_document' && tc.status === 'done' && tc.args?.doc_id
  const isClickable = isSearchDone || isDocDone

  function handleClick() {
    if (isSearchDone) {
      window.dispatchEvent(new CustomEvent('open-search-sheet', {
        detail: { query: tc.args?.query || '', results: tc.results },
      }))
    } else if (isDocDone) {
      window.dispatchEvent(new CustomEvent('open-doc-panel', {
        detail: { doc_id: tc.args.doc_id, title: tc.title, summary: tc.summary },
      }))
    }
  }

  return (
    <div
      className={`tool-call-item${isRunning ? ' running' : ''}${isClickable ? ' clickable' : ''}`}
      onClick={handleClick}
    >
      <span className="tool-call-icon">
        {isRunning ? <Loader size={13} className="spin" /> : <Icon size={13} />}
      </span>
      {tc.name === 'search_lex_uz' && tc.args?.query && (
        <span className="tool-call-detail">{tc.args.query}</span>
      )}
      {tc.name === 'read_lex_uz_document' && (
        <span className="tool-call-detail">
          {tc.title || (tc.args?.doc_id ? `#${tc.args.doc_id}` : '')}
        </span>
      )}
      {tc.name === 'search_lex_uz' && tc.status === 'done' && !tc.error && tc.totalFound != null && (
        <span className="tool-call-result">{tc.totalFound.toLocaleString()} ta topildi</span>
      )}
      {tc.error && <span className="tool-call-error">xato</span>}
    </div>
  )
}

function AiActions({ message, onRetry }) {
  const [copied, setCopied] = useState(false)

  function copyText() {
    navigator.clipboard.writeText(stripMarkdown(message.content)).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }

  return (
    <div className="ai-actions">
      <SpeakButton content={message.content} />
      <button className="ai-action-btn" onClick={copyText} title="Copy response">
        {copied ? <Check size={16} /> : <Copy size={16} />}
      </button>
      <button className="ai-action-btn" onClick={() => onRetry?.(message.id)} title="Try again">
        <RefreshCw size={16} />
      </button>
    </div>
  )
}

function AiContent({ message, onRetry }) {
  const { events = [], content, isStreaming } = message
  const text = content
    .replace(/ /g, ' ')
    .replace(/[ \t]+$/gm, '')
    .replace(/\n{3,}/g, '\n\n')

  const lastEvent = events[events.length - 1]
  const toolCalls = events.filter(ev => ev.type === 'tool_call')

  // Show the reasoning timer whenever streaming with no content yet.
  // A single element at a fixed JSX position ensures the timer never resets
  // when the condition switches between "waiting" and "active thinking" states.
  const isReasoning = isStreaming && !content

  return (
    <div className={`ai-text${message.isError ? ' ai-error' : ''}`}>
      {toolCalls.length > 0 && (
        <div className="tool-calls-group">
          {toolCalls.map((tc, i) => <ToolCallItem key={i} tc={tc} />)}
        </div>
      )}
      {isReasoning && <ReasoningBlock isActive={true} />}
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks]}
        components={{
          p: ({ children }) => <p>{children}</p>,
          ul: ({ children }) => <ul>{children}</ul>,
          ol: ({ children }) => <ol>{children}</ol>,
          li: ({ children }) => <li>{children}</li>,
          strong: ({ children }) => <strong>{children}</strong>,
          em: ({ children }) => <em>{children}</em>,
          h1: ({ children }) => <h1>{children}</h1>,
          h2: ({ children }) => <h2>{children}</h2>,
          h3: ({ children }) => <h3>{children}</h3>,
          a: ({ children, href }) => (
            <a href={href} target="_blank" rel="noreferrer">{children}</a>
          ),
          pre: ({ children }) => <>{children}</>,
          code({ inline, className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || '')
            if (!inline && match) {
              return <CodeBlock language={match[1]}>{children}</CodeBlock>
            }
            return <code className={className} {...props}>{children}</code>
          },
        }}
      >
        {text}
      </ReactMarkdown>
      {isStreaming && content && <span className="stream-cursor" />}
      {!isStreaming && content && (
        <AiActions message={message} onRetry={onRetry} />
      )}
    </div>
  )
}

function UserActions({ message, onEdit }) {
  const [copied, setCopied] = useState(false)

  function copyText() {
    navigator.clipboard.writeText(message.content).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }

  return (
    <div className="user-actions">
      <button className="ai-action-btn" onClick={copyText} title="Copy message">
        {copied ? <Check size={16} /> : <Copy size={16} />}
      </button>
      <button className="ai-action-btn" onClick={() => onEdit?.(message.id)} title="Edit message">
        <Pencil size={16} />
      </button>
    </div>
  )
}

export default function MessageBubble({ message, onRetry, onEdit }) {
  const isUser = message.role === 'user'

  if (isUser) {
    return (
      <div className="msg-row user">
        <div className="user-msg-wrap">
          <div className="user-bubble">
            {message.content}
            <MediaGrid media={message.media} />
          </div>
          <UserActions message={message} onEdit={onEdit} />
        </div>
      </div>
    )
  }

  return (
    <div className="msg-row assistant">
      <AiContent message={message} onRetry={onRetry} />
    </div>
  )
}
