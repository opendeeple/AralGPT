import { useState, useEffect, useRef, Fragment, Children, isValidElement, cloneElement, type KeyboardEvent, type ReactNode, type ReactElement } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkBreaks from 'remark-breaks'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import {
  Code2, Copy, Check, Volume2, Square, RefreshCw, Pencil,
  Search, FileText, Loader, ChevronDown, BookOpen,
} from 'lucide-react'
import { getTextContent, formatTime } from '../hooks/useChat'
import type { AssistantMsg, ChatMessage, LexCallSeg, Media, SubCallSeg, UserMsg } from '../types'
import { cn } from '@/lib/utils'
import { toastSuccess, toastError } from '@/lib/toast'
import { Button } from '@/components/ui/button'
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from '@/components/ui/collapsible'
import { Tooltip, TooltipTrigger, TooltipContent } from '@/components/ui/tooltip'

const LANG_DISPLAY: Record<string, string> = {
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

function stripMarkdown(text: string): string {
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
// react-syntax-highlighter's Prism renderer injects inline `style={...}` on
// every element, which always wins the cascade over ordinary utility classes.
// The `!` (important) Tailwind modifier on the wrapper's descendant selectors
// below is what reliably overrides it — no hand-written CSS involved.

function CodeBlock({ language, children }: { language?: string; children?: ReactNode }) {
  const [copied, setCopied] = useState(false)
  const code = String(children).replace(/\n$/, '')
  const langKey = (language || '').toLowerCase()
  const langDisplay = LANG_DISPLAY[langKey]
    || (langKey ? langKey.charAt(0).toUpperCase() + langKey.slice(1) : 'Code')

  function copy() {
    navigator.clipboard.writeText(code).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
      toastSuccess('Nusxalandi')
    }).catch(() => toastError('Nusxalash amalga oshmadi'))
  }

  return (
    <div
      className={cn(
        'my-2 overflow-hidden rounded-xl border bg-code-bg font-mono',
        '[&_pre]:!m-0 [&_pre]:!overflow-visible [&_pre]:!rounded-none [&_pre]:!bg-transparent [&_pre]:!p-0',
        '[&_code]:!m-0 [&_code]:!overflow-visible [&_code]:!rounded-none [&_code]:!bg-transparent [&_code]:!p-0',
        '[&>div:last-child]:!p-4'
      )}
    >
      <div className="flex items-center justify-between border-b px-4 py-2">
        <span className="flex items-center gap-1.5 font-sans text-xs font-medium text-foreground">
          <Code2 size={14} className="shrink-0 text-code-icon" />
          {langDisplay}
        </span>
        <Button
          variant="ghost"
          size="icon-sm"
          className="text-muted-foreground hover:text-foreground"
          onClick={copy}
          title="Kodni nusxalash"
        >
          {copied ? <Check size={15} /> : <Copy size={15} />}
        </Button>
      </div>
      <SyntaxHighlighter
        style={CODE_STYLE}
        language={langKey || 'text'}
        PreTag="div"
        customStyle={{
          margin: 0, padding: 0, background: 'transparent',
          fontSize: '0.8125rem', fontFamily: 'var(--font-mono)', lineHeight: '1.65',
        }}
        codeTagProps={{ style: { fontFamily: 'var(--font-mono)', background: 'transparent' } }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  )
}

// ── Markdown components shared across all text segments ──────────────────────

// `isBlockCode` is a custom prop injected by the `pre` override below so the
// `code` override can distinguish fenced blocks from inline code — it is not
// part of react-markdown's Components contract, hence the local prop types.
interface MdCodeProps {
  className?: string
  children?: ReactNode
  isBlockCode?: boolean
  node?: unknown
}

const MD_COMPONENTS: Components = {
  p: ({ children }) => <p className="mb-2.5 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="mb-2.5 ml-6 list-disc space-y-1.5 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2.5 ml-6 list-decimal space-y-1.5 last:mb-0">{children}</ol>,
  li: ({ children }) => <li className="pl-1 leading-[1.65]">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  h1: ({ children }) => <h2 className="mt-4 mb-1.5 text-[1.15rem] leading-tight font-semibold">{children}</h2>,
  h2: ({ children }) => <h3 className="mt-4 mb-1.5 text-[1.05rem] leading-tight font-semibold">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-4 mb-1.5 text-[0.95rem] leading-tight font-semibold">{children}</h4>,
  a: ({ children, href }) => (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="text-lex underline decoration-lex/35 underline-offset-3 break-all hover:decoration-lex"
    >
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 pl-3 text-muted-foreground">{children}</blockquote>
  ),
  table: ({ children }) => (
    <table className="my-2 w-full border-collapse">{children}</table>
  ),
  th: ({ children }) => (
    <th className="border px-2.5 py-1.5 text-[0.8125rem] font-semibold bg-muted">{children}</th>
  ),
  td: ({ children }) => (
    <td className="border px-2.5 py-1.5 text-[0.8125rem]">{children}</td>
  ),
  pre({ children }) {
    return (
      <>
        {Children.map(children, child =>
          isValidElement(child)
            ? cloneElement(child as ReactElement<MdCodeProps>, { isBlockCode: true })
            : child
        )}
      </>
    )
  },
  code(props) {
    const { className, children, isBlockCode, node: _node, ...rest } = props as MdCodeProps
    const match = /language-(\w+)/.exec(className || '')
    if (isBlockCode) {
      return <CodeBlock language={match?.[1]}>{children}</CodeBlock>
    }
    return (
      <code className={cn('rounded bg-muted px-1.5 py-0.5 font-mono text-[0.8125rem]', className)} {...rest}>
        {children}
      </code>
    )
  },
}

export function Markdown({ text }: { text: string }) {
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

export function ReasoningBlock({ isActive, thinkingText }: { isActive: boolean; thinkingText: string }) {
  const [elapsed, setElapsed] = useState(0)
  const [open, setOpen] = useState(false)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (isActive) {
      setElapsed(0)
      timerRef.current = setInterval(() => setElapsed(s => s + 1), 1000)
    } else if (timerRef.current) {
      clearInterval(timerRef.current)
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
    }
  }, [isActive])

  if (!isActive && !thinkingText) return null
  const canToggle = !isActive && !!thinkingText

  return (
    <Collapsible open={open} onOpenChange={setOpen} disabled={!canToggle} className="mb-2.5">
      <CollapsibleTrigger asChild>
        <button
          className={cn(
            'inline-flex items-center gap-1.5 py-1 text-sm text-muted-foreground transition-colors',
            canToggle ? 'cursor-pointer hover:text-foreground' : 'cursor-default'
          )}
        >
          <span className={cn('size-2 shrink-0 rounded-full bg-muted-foreground', isActive && 'animate-pulse bg-primary')} />
          <span className="tracking-wide">{isActive ? 'Reasoning…' : `Thought for ${elapsed}s`}</span>
          {isActive && <span className="font-mono text-xs text-muted-foreground/70">{elapsed}s</span>}
          {canToggle && (
            <ChevronDown size={12} className={cn('size-3 transition-transform', open && 'rotate-180')} />
          )}
        </button>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="mt-1.5 max-h-64 overflow-y-auto border-l-2 py-2.5 pl-3 text-xs leading-relaxed whitespace-pre-wrap break-words text-muted-foreground">
          {thinkingText}
        </div>
      </CollapsibleContent>
    </Collapsible>
  )
}

// ── Media grid ───────────────────────────────────────────────────────────────

function MediaGrid({ media }: { media?: Media[] }) {
  if (!media || media.length === 0) return null
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {media.map((item, i) => (
        <div key={item._id ?? i} className="h-20 w-[110px] overflow-hidden rounded-xl border">
          <img src={item.data_url} alt={item.filename} className="h-full w-full object-cover" />
        </div>
      ))}
    </div>
  )
}

// ── Legal article tags ───────────────────────────────────────────────────────

export function LegalArticleTags({ articles }: { articles?: string[] }) {
  if (!articles?.length) return null
  return (
    <div className="my-2 flex flex-col gap-2 border-l-2 border-lex/35 py-2 pl-3">
      {articles.map((source, i) => (
        <span key={i} className="flex items-center gap-1.5 text-[0.6875rem] font-medium text-muted-foreground">
          <BookOpen size={11} className="shrink-0" />
          <span className="text-foreground">{source}</span>
        </span>
      ))}
    </div>
  )
}

// ── Tool chips (search_lex_articles, legacy list_lex_documents) ──────────────

export function ToolChip({ tc }: { tc: SubCallSeg }) {
  const isSearch = tc.name === 'list_lex_documents' || tc.name === 'search_lex_articles'
  const isRunning = tc.status === 'running'

  const isClickable = !isRunning && !tc.error && Boolean(
    (isSearch && tc.results && tc.results.length > 0) ||
    (!isSearch && tc.docId)
  )

  function handleClick() {
    if (isSearch) {
      window.dispatchEvent(new CustomEvent('open-search-sheet', {
        detail: { query: String(tc.args?.query ?? ''), results: tc.results ?? [] },
      }))
    } else {
      window.dispatchEvent(new CustomEvent('open-doc-panel', {
        detail: { doc_id: tc.docId ?? '', title: tc.title ?? '', summary: tc.summary },
      }))
    }
  }

  const Icon = isSearch ? Search : FileText
  const label = isSearch
    ? [tc.args?.type ?? tc.args?.query, tc.dateFilter].filter(Boolean).join(' · ')
    : [tc.title, tc.args?.query].filter(Boolean).join(' · ') || 'o\'qish'

  return (
    <span
      className={cn(
        'inline-flex w-fit shrink-0 items-center gap-1.5 self-start rounded-full border bg-muted/50 px-2.5 py-1 text-[0.6875rem] whitespace-nowrap text-muted-foreground transition-colors select-none',
        isRunning && 'border-lex/40 text-lex',
        isClickable && 'cursor-pointer hover:border-lex/50 hover:text-foreground'
      )}
      onClick={isClickable ? handleClick : undefined}
      role={isClickable ? 'button' : undefined}
      tabIndex={isClickable ? 0 : undefined}
      onKeyDown={isClickable ? (e: KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') handleClick() } : undefined}
    >
      {isRunning ? <Loader size={11} className="animate-spin" /> : <Icon size={11} />}
      <span className="max-w-[70vw] overflow-hidden text-ellipsis whitespace-nowrap text-foreground sm:max-w-[46ch]">{label}</span>
      {isSearch && !isRunning && !tc.error && tc.totalFound != null && (
        <span className="text-success tabular-nums">
          {tc.returned != null ? `${tc.returned}/` : ''}{tc.totalFound.toLocaleString()}
        </span>
      )}
      {tc.error && <span className="text-destructive">xato</span>}
    </span>
  )
}

// ── Lex activity block ───────────────────────────────────────────────────────

export function LexBlock({ tc }: { tc: LexCallSeg }) {
  const isRunning = tc.status === 'running'
  const [open, setOpen] = useState(true)

  useEffect(() => {
    if (!isRunning) setOpen(false)
  }, [isRunning])

  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      disabled={isRunning}
      className="my-2 flex flex-col gap-1.5 border-l-2 border-lex/35 py-2 pl-3"
    >
      <CollapsibleTrigger asChild>
        <button
          className={cn(
            'flex w-full items-center gap-1.5 text-[0.6875rem] font-medium text-muted-foreground select-none',
            isRunning ? 'cursor-default text-lex' : 'cursor-pointer hover:text-lex'
          )}
        >
          <BookOpen size={11} />
          <span>lex.uz</span>
          {typeof tc.args?.query === 'string' && tc.args.query && (
            <span className="max-w-70 overflow-hidden text-ellipsis whitespace-nowrap font-normal text-muted-foreground/70">
              {tc.args.query}
            </span>
          )}
          {isRunning
            ? <Loader size={11} className="ml-auto shrink-0 animate-spin" />
            : <ChevronDown size={12} className={cn('ml-auto shrink-0 transition-transform', !open && '-rotate-90')} />
          }
        </button>
      </CollapsibleTrigger>
      <CollapsibleContent className="flex flex-col gap-1.5">
        {(tc.subSegments || []).map((sub, i) => {
          if (sub.type === 'text') {
            if (!sub.text.trim()) return null
            return <span key={i} className="text-[0.8125rem] leading-relaxed text-muted-foreground">{sub.text.trim()}</span>
          }
          if (sub.type === 'tool_call') {
            return <ToolChip key={i} tc={sub} />
          }
          return null
        })}
        {isRunning && <span className="ml-0.5 inline-block h-3.5 w-0.5 animate-pulse bg-current align-text-bottom" />}
      </CollapsibleContent>
    </Collapsible>
  )
}

// ── AI message content ───────────────────────────────────────────────────────

function SpeakButton({ text }: { text: string }) {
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
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={speaking ? "To'xtatish" : "Ovozli o'qish"}
          className={cn('text-muted-foreground hover:text-foreground', speaking && 'text-destructive hover:text-destructive')}
          onClick={toggle}
        >
          {speaking ? <Square size={13} /> : <Volume2 size={16} />}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{speaking ? "To'xtatish" : "Ovozli o'qish"}</TooltipContent>
    </Tooltip>
  )
}

function AiActions({ message, onRetry }: { message: AssistantMsg; onRetry?: (id: string) => void }) {
  const [copied, setCopied] = useState(false)
  const text = getTextContent(message)
  const hasText = !!text.trim()

  function copyText() {
    navigator.clipboard.writeText(stripMarkdown(text)).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
      toastSuccess('Nusxalandi')
    }).catch(() => toastError('Nusxalash amalga oshmadi'))
  }

  return (
    <div className="mt-3 flex items-center gap-0.5">
      {hasText && <SpeakButton text={text} />}
      {hasText && (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Javobni nusxalash"
              className="text-muted-foreground hover:text-foreground"
              onClick={copyText}
            >
              {copied ? <Check size={16} /> : <Copy size={16} />}
            </Button>
          </TooltipTrigger>
          <TooltipContent>Javobni nusxalash</TooltipContent>
        </Tooltip>
      )}
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Qayta urinish"
            className="text-muted-foreground hover:text-foreground"
            onClick={() => onRetry?.(message.id)}
          >
            <RefreshCw size={16} />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Qayta urinish</TooltipContent>
      </Tooltip>
      {message.createdAt && (
        <span className="ml-1 text-[0.6875rem] text-muted-foreground">{formatTime(message.createdAt)}</span>
      )}
    </div>
  )
}

function AiContent({ message, onRetry }: { message: AssistantMsg; onRetry?: (id: string) => void }) {
  const { segments = [], thinking = '', isStreaming } = message
  const hasText = segments.some(s => s.type === 'text' && s.text.trim())
  // Only show "Reasoning…" when absolutely nothing has started yet
  const isWaiting = isStreaming && segments.length === 0 && !thinking

  return (
    <div className={cn('text-base leading-relaxed text-foreground', message.isError && 'text-destructive')}>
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
                <span className="ml-0.5 inline-block h-3.5 w-0.5 animate-pulse bg-current align-text-bottom" />
              )}
            </Fragment>
          )
        }
        if (seg.type === 'tool_call' && seg.name === 'lex') {
          return <LexBlock key={i} tc={seg} />
        }
        return null
      })}

      <LegalArticleTags articles={message.articles} />

      {!isStreaming && (hasText || message.isError) && (
        <AiActions message={message} onRetry={onRetry} />
      )}
    </div>
  )
}

// ── User message ─────────────────────────────────────────────────────────────

function UserActions({ message, onEdit }: { message: UserMsg; onEdit?: (id: string) => void }) {
  const [copied, setCopied] = useState(false)

  function copyText() {
    navigator.clipboard.writeText(message.content).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
      toastSuccess('Nusxalandi')
    }).catch(() => toastError('Nusxalash amalga oshmadi'))
  }

  return (
    <div className="flex gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 max-sm:opacity-100">
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Xabarni nusxalash"
            className="text-muted-foreground hover:text-foreground"
            onClick={copyText}
          >
            {copied ? <Check size={16} /> : <Copy size={16} />}
          </Button>
        </TooltipTrigger>
        <TooltipContent>Xabarni nusxalash</TooltipContent>
      </Tooltip>
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Xabarni tahrirlash"
            className="text-muted-foreground hover:text-foreground"
            onClick={() => onEdit?.(message.id)}
          >
            <Pencil size={16} />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Xabarni tahrirlash</TooltipContent>
      </Tooltip>
    </div>
  )
}

// ── Export ───────────────────────────────────────────────────────────────────

interface MessageBubbleProps {
  message: ChatMessage
  onRetry?: (id: string) => void
  onEdit?: (id: string) => void
}

export default function MessageBubble({ message, onRetry, onEdit }: MessageBubbleProps) {
  if (message.role === 'user') {
    return (
      <div className="group mx-auto flex w-full max-w-3xl animate-in fade-in slide-in-from-bottom-1 justify-end px-4 duration-150">
        <div className="flex max-w-[75%] flex-col items-end gap-1">
          <div className="rounded-3xl bg-muted px-4 py-2.5 text-base leading-relaxed break-words whitespace-pre-wrap">
            {message.content}
            <MediaGrid media={message.media} />
          </div>
          <div className="flex items-center gap-2">
            <UserActions message={message} onEdit={onEdit} />
            {message.createdAt && (
              <span className="text-[0.6875rem] text-muted-foreground">{formatTime(message.createdAt)}</span>
            )}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto w-full max-w-3xl animate-in fade-in slide-in-from-bottom-1 px-4 duration-150">
      <AiContent message={message} onRetry={onRetry} />
    </div>
  )
}
