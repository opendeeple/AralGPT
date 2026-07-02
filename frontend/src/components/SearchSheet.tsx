import { X, ExternalLink } from 'lucide-react'
import { Dialog as SheetPrimitive } from 'radix-ui'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkBreaks from 'remark-breaks'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent } from '@/components/ui/sheet'
import { useMediaQuery } from '@/hooks/use-media-query'
import type { RefObject } from 'react'
import type { PanelState, SearchResult } from '../types'

interface PanelHeaderProps {
  title: string
  count?: string | null
  extHref?: string
  onClose: () => void
}

function PanelHeader({ title, count, extHref, onClose }: PanelHeaderProps) {
  return (
    <div className="flex shrink-0 items-center justify-between gap-3 border-b px-4 py-3.5">
      <span className="flex-1 truncate text-[0.8125rem] font-medium">{title}</span>
      {count != null && <span className="shrink-0 text-xs text-muted-foreground">{count}</span>}
      {extHref && (
        <a
          href={extHref}
          target="_blank"
          rel="noreferrer"
          title="Lex.uz da ochish"
          className="shrink-0 text-muted-foreground hover:text-foreground"
        >
          <ExternalLink size={14} />
        </a>
      )}
      <Button variant="ghost" size="icon-sm" onClick={onClose} title="Yopish" aria-label="Yopish">
        <X size={16} />
      </Button>
    </div>
  )
}

// Always shows results the agent already fetched via list_lex_documents —
// there's no live lex.uz search to fall back to (see /api/search removal).
function SearchPanel({ query, initialResults, onClose }: { query: string; initialResults: SearchResult[]; onClose: () => void }) {
  const results = initialResults || []

  function handleItemClick(r: SearchResult) {
    window.dispatchEvent(new CustomEvent('open-doc-panel', {
      detail: { doc_id: r.doc_id, title: r.title, summary: r.summary }
    }))
  }

  return (
    <>
      <PanelHeader
        title={query}
        count={results.length > 0 ? `${results.length.toLocaleString()} ta` : null}
        onClose={onClose}
      />
      <div className="flex-1 overflow-y-auto">
        {results.map((r) => (
          <div
            key={r.doc_id}
            role="button"
            tabIndex={0}
            onClick={() => handleItemClick(r)}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleItemClick(r) }}
            className="relative flex cursor-pointer flex-col gap-0.5 border-b px-4 py-3 transition-colors hover:bg-foreground/5"
          >
            <span className="pr-5 text-[0.8rem] leading-snug">{r.title}</span>
            <span className="text-[0.6875rem] text-muted-foreground">
              {[r.doc_type, r.date, r.reg_num].filter(Boolean).join(' · ')}
            </span>
            <a
              href={r.url}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              title="Lex.uz da ochish"
              className="absolute top-3.5 right-3.5 text-muted-foreground"
            >
              <ExternalLink size={11} />
            </a>
          </div>
        ))}

        {results.length === 0 && (
          <p className="p-6 text-center text-[0.8125rem] text-muted-foreground">Natija topilmadi</p>
        )}
      </div>
    </>
  )
}

function DocPanel({ doc_id, title, summary, onClose }: { doc_id: string; title?: string; summary?: string; onClose: () => void }) {
  const lexUrl = `https://lex.uz/uz/docs/${doc_id}`

  return (
    <>
      <PanelHeader title={title || doc_id} extHref={lexUrl} onClose={onClose} />
      <div className="flex-1 overflow-y-auto">
        {summary ? (
          <div className="p-5 text-[0.8125rem] leading-[1.7] [&_h1]:mt-3 [&_h1]:mb-1 [&_h1]:text-sm [&_h1]:font-semibold [&_h2]:mt-3 [&_h2]:mb-1 [&_h2]:text-sm [&_h2]:font-semibold [&_h3]:mt-3 [&_h3]:mb-1 [&_h3]:text-sm [&_h3]:font-semibold [&_li]:mb-0.5 [&_ol]:mb-2.5 [&_ol]:pl-5 [&_p]:mb-2.5 [&_strong]:font-semibold [&_ul]:mb-2.5 [&_ul]:pl-5">
            <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]}>
              {summary}
            </ReactMarkdown>
          </div>
        ) : (
          <p className="p-6 text-center text-[0.8125rem] text-muted-foreground">Xulosa mavjud emas</p>
        )}
      </div>
    </>
  )
}

interface SidePanelProps {
  panel: PanelState | null
  onClose: () => void
  containerRef?: RefObject<HTMLDivElement | null>
}

export default function SidePanel({ panel, onClose, containerRef }: SidePanelProps) {
  const isDesktop = useMediaQuery('(min-width: 768px)')
  if (!panel) return null

  const content = panel.type === 'doc'
    ? <DocPanel key={panel._id} doc_id={panel.doc_id} title={panel.title} summary={panel.summary} onClose={onClose} />
    : <SearchPanel key={panel._id} query={panel.query} initialResults={panel.results} onClose={onClose} />

  if (isDesktop) {
    const label = panel.type === 'doc' ? (panel.title || panel.doc_id) : panel.query
    return (
      <Sheet open modal={false} onOpenChange={(open) => { if (!open) onClose() }}>
        <SheetPrimitive.Portal container={containerRef?.current}>
          <SheetPrimitive.Content
            aria-label={label}
            className="flex w-[clamp(360px,38vw,560px)] shrink-0 flex-col overflow-hidden border-l bg-card outline-none"
          >
            {content}
          </SheetPrimitive.Content>
        </SheetPrimitive.Portal>
      </Sheet>
    )
  }

  return (
    <Sheet open onOpenChange={(open) => { if (!open) onClose() }}>
      <SheetContent side="right" showCloseButton={false} className="w-full gap-0 p-0 sm:max-w-sm">
        {content}
      </SheetContent>
    </Sheet>
  )
}
