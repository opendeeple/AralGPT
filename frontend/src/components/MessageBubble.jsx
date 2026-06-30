import { useState, useEffect, useRef, Fragment, Children, isValidElement, cloneElement } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkBreaks from 'remark-breaks'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import {
  Code2, Copy, Check, Volume2, Square, RefreshCw, Pencil,
  Search, FileText, Loader, ChevronDown, BookOpen,
} from 'lucide-react'
import { getTextContent } from '../hooks/useChat'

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
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`[^`]+`/g, '')
    .replace(/#{1,6}\s/g, '')
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/\*(.+?)\*/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/^[-*+]\s/gm, '')
    .replace(/^\d+\.\s/gm, '')
    .trim()
}

// ── Code block ──────────────────────────────────────────────────────────────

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
    }).catch(() => {})
  }

  return (
    <div className="code-block">
      <div className="code-header">
        <span className="code-lang">
          <Code2 size={14} className="code-icon" />
          {langDisplay}
        </span>
        <button className="code-copy" onClick={copy} title="Kodni nusxalash">
          {copied ? <Check size={15} /> : <Copy size={15} />}
        </button>
      </div>
      <SyntaxHighlighter
        style={CODE_STYLE}
        language={langKey || 'text'}
        PreTag="div"
        customStyle={{
          margin: 0, padding: 0, background: 'transparent',
          fontSize: '0.8125rem', fontFamily: 'var(--mono)', lineHeight: '1.65',
        }}
        codeTagProps={{ style: { fontFamily: 'var(--mono)', background: 'transparent' } }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  )
}

// ── Markdown components shared across all text segments ──────────────────────

const MD_COMPONENTS = {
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
  pre({ children }) {
    return (
      <>
        {Children.map(children, child =>
          isValidElement(child) ? cloneElement(child, { isBlockCode: true }) : child
        )}
      </>
    )
  },
  code({ className, children, isBlockCode, node: _node, ...props }) {
    const match = /language-(\w+)/.exec(className || '')
    if (isBlockCode) {
      return <CodeBlock language={match?.[1]}>{children}</CodeBlock>
    }
    return <code className={className} {...props}>{children}</code>
  },
}

function Markdown({ text }) {
  const clean = text
    .replace(/ /g, ' ')
    .replace(/[ \t]+$/gm, '')
    .replace(/\n{3,}/g, '\n\n')
  if (!clean.trim()) return null
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]} components={MD_COMPONENTS}>
      {clean}
    </ReactMarkdown>
  )
}

// ── Reasoning block ──────────────────────────────────────────────────────────

function ReasoningBlock({ isActive, thinkingText }) {
  const [elapsed, setElapsed] = useState(0)
  const [open, setOpen] = useState(false)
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

  if (!isActive && !thinkingText) return null

  return (
    <div className="reasoning-block">
      <button
        className="reasoning-toggle"
        style={{ cursor: isActive || !thinkingText ? 'default' : 'pointer' }}
        onClick={() => { if (!isActive && thinkingText) setOpen(o => !o) }}
        aria-expanded={open}
      >
        <span className={`reasoning-dot${isActive ? ' active' : ''}`} />
        <span className="reasoning-label">
          {isActive ? 'Reasoning…' : `Thought for ${elapsed}s`}
        </span>
        <span className="reasoning-timer">{isActive ? `${elapsed}s` : ''}</span>
        {!isActive && thinkingText && (
          <ChevronDown size={12} className={`reasoning-chevron${open ? ' open' : ''}`} />
        )}
      </button>
      {open && thinkingText && (
        <div className="reasoning-content">{thinkingText}</div>
      )}
    </div>
  )
}

// ── Media grid ───────────────────────────────────────────────────────────────

function MediaGrid({ media }) {
  if (!media || media.length === 0) return null
  return (
    <div className="media-grid">
      {media.map((item, i) => (
        <div key={item._id ?? i} className="media-thumb">
          <img src={item.data_url} alt={item.filename} />
        </div>
      ))}
    </div>
  )
}

// ── Tool chips (list_lex_documents, read_lex) ────────────────────────────────

function ToolChip({ tc }) {
  const isSearch = tc.name === 'list_lex_documents'
  const isRunning = tc.status === 'running'

  const isClickable = !isRunning && !tc.error && (
    (isSearch && tc.results?.length > 0) ||
    (!isSearch && tc.docId)
  )

  function handleClick() {
    if (isSearch) {
      window.dispatchEvent(new CustomEvent('open-search-sheet', {
        detail: { query: tc.args?.query || '', results: tc.results },
      }))
    } else {
      window.dispatchEvent(new CustomEvent('open-doc-panel', {
        detail: { doc_id: tc.docId, title: tc.title, summary: tc.summary },
      }))
    }
  }

  const Icon = isSearch ? Search : FileText
  const label = isSearch
    ? [tc.args?.type, `${tc.args?.page ?? 1}-sahifa`].join(' · ')
    : (tc.title || tc.args?.query || 'o\'qish')

  return (
    <span
      className={`tool-chip${isRunning ? ' running' : ''}${isClickable ? ' clickable' : ''}`}
      onClick={isClickable ? handleClick : undefined}
      role={isClickable ? 'button' : undefined}
      tabIndex={isClickable ? 0 : undefined}
      onKeyDown={isClickable ? (e) => { if (e.key === 'Enter' || e.key === ' ') handleClick() } : undefined}
    >
      {isRunning ? <Loader size={11} className="spin" /> : <Icon size={11} />}
      <span className="tool-chip-label">{label}</span>
      {isSearch && !isRunning && !tc.error && tc.totalFound != null && (
        <span className="tool-chip-count">
          {tc.returned != null ? `${tc.returned}/` : ''}{tc.totalFound.toLocaleString()}
        </span>
      )}
      {tc.error && <span className="tool-chip-err">xato</span>}
    </span>
  )
}

// ── Lex activity block ───────────────────────────────────────────────────────

function LexBlock({ tc }) {
  const isRunning = tc.status === 'running'
  const [open, setOpen] = useState(true)

  useEffect(() => {
    if (!isRunning) setOpen(false)
  }, [isRunning])

  return (
    <div className={`lex-block${isRunning ? ' running' : ''}`}>
      <button
        className="lex-block-header"
        onClick={() => { if (!isRunning) setOpen(o => !o) }}
        disabled={isRunning}
      >
        <BookOpen size={11} />
        <span className="lex-block-title">lex.uz</span>
        {tc.args?.query && (
          <span className="lex-block-query">{tc.args.query}</span>
        )}
        {isRunning
          ? <Loader size={11} className="spin lex-chevron" />
          : <ChevronDown size={12} className={`lex-chevron${open ? '' : ' collapsed'}`} />
        }
      </button>

      {open && (
        <div className="lex-block-body">
          {(tc.subSegments || []).map((sub, i) => {
            if (sub.type === 'text') {
              if (!sub.text.trim()) return null
              return <span key={i} className="lex-narration">{sub.text.trim()}</span>
            }
            if (sub.type === 'tool_call') {
              return <ToolChip key={i} tc={sub} />
            }
            return null
          })}
          {isRunning && <span className="stream-cursor" />}
        </div>
      )}
    </div>
  )
}

// ── AI message content ───────────────────────────────────────────────────────

function SpeakButton({ text }) {
  const [speaking, setSpeaking] = useState(false)
  if (typeof window === 'undefined' || !window.speechSynthesis) return null

  function toggle() {
    if (speaking) {
      window.speechSynthesis.cancel()
      setSpeaking(false)
    } else {
      const utter = new SpeechSynthesisUtterance(stripMarkdown(text))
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
      title={speaking ? "To'xtatish" : "Ovozli o'qish"}
    >
      {speaking ? <Square size={13} /> : <Volume2 size={16} />}
    </button>
  )
}

function AiActions({ message, onRetry }) {
  const [copied, setCopied] = useState(false)
  const text = getTextContent(message)

  function copyText() {
    navigator.clipboard.writeText(stripMarkdown(text)).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    }).catch(() => {})
  }

  return (
    <div className="ai-actions">
      <SpeakButton text={text} />
      <button className="ai-action-btn" onClick={copyText} title="Javobni nusxalash">
        {copied ? <Check size={16} /> : <Copy size={16} />}
      </button>
      <button
        className="ai-action-btn"
        onClick={() => onRetry?.(message.id)}
        title="Qayta urinish"
      >
        <RefreshCw size={16} />
      </button>
    </div>
  )
}

function AiContent({ message, onRetry }) {
  const { segments = [], thinking = '', isStreaming } = message
  const hasText = segments.some(s => s.type === 'text' && s.text.trim())
  // Only show "Reasoning…" when absolutely nothing has started yet
  const isWaiting = isStreaming && segments.length === 0 && !thinking

  return (
    <div className={`ai-text${message.isError ? ' ai-error' : ''}`}>
      {(isWaiting || thinking) && (
        <ReasoningBlock isActive={isWaiting} thinkingText={thinking} />
      )}

      {segments.map((seg, i) => {
        if (seg.type === 'text') {
          const isLastSeg = i === segments.length - 1
          return (
            <Fragment key={i}>
              <Markdown text={seg.text} />
              {isStreaming && isLastSeg && seg.text && (
                <span className="stream-cursor" />
              )}
            </Fragment>
          )
        }
        if (seg.type === 'tool_call' && seg.name === 'lex') {
          return <LexBlock key={i} tc={seg} />
        }
        // Fallback top-level chip (shouldn't normally occur)
        if (seg.type === 'tool_call') {
          return <ToolChip key={i} tc={seg} />
        }
        return null
      })}

      {!isStreaming && hasText && (
        <AiActions message={message} onRetry={onRetry} />
      )}
    </div>
  )
}

// ── User message ─────────────────────────────────────────────────────────────

function UserActions({ message, onEdit }) {
  const [copied, setCopied] = useState(false)

  function copyText() {
    navigator.clipboard.writeText(message.content).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    }).catch(() => {})
  }

  return (
    <div className="user-actions">
      <button className="ai-action-btn" onClick={copyText} title="Xabarni nusxalash">
        {copied ? <Check size={16} /> : <Copy size={16} />}
      </button>
      <button
        className="ai-action-btn"
        onClick={() => onEdit?.(message.id)}
        title="Xabarni tahrirlash"
      >
        <Pencil size={16} />
      </button>
    </div>
  )
}

// ── Export ───────────────────────────────────────────────────────────────────

export default function MessageBubble({ message, onRetry, onEdit }) {
  if (message.role === 'user') {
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
