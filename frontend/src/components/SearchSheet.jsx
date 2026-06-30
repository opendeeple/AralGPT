import { useState, useEffect } from 'react'
import { X, ExternalLink, Loader } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkBreaks from 'remark-breaks'

const PAGE_SIZE = 20

function SearchPanel({ query, initialResults, onClose }) {
  // If the agent already provided filtered results, show them directly — no re-fetch.
  const agentResults = initialResults && initialResults.length > 0
  const [results, setResults] = useState(initialResults || [])
  const [totalFound, setTotalFound] = useState(agentResults ? initialResults.length : 0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (agentResults) return // agent already filtered — skip lex.uz re-fetch
    if (!query) return
    fetchPage(query, 1, true)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps — runs once on mount (key forces remount per query)

  async function fetchPage(q, p, reset = false) {
    setLoading(true)
    try {
      const res = await fetch(`/api/search?query=${encodeURIComponent(q)}&page=${p}&limit=${PAGE_SIZE}`)
      const data = await res.json()
      const incoming = data.results || []
      setResults(prev => reset ? incoming : [...prev, ...incoming])
      setTotalFound(data.total_found || 0)
    } finally {
      setLoading(false)
    }
  }

  function loadMore() {
    const next = page + 1
    setPage(next)
    fetchPage(query, next)
  }

  const hasMore = !agentResults && results.length < totalFound

  return (
    <div className="results-panel">
      <div className="results-panel-header">
        <span className="results-panel-title">{query}</span>
        {totalFound > 0 && (
          <span className="results-panel-count">{totalFound.toLocaleString()} ta</span>
        )}
        <button className="results-panel-close" onClick={onClose} title="Yopish">
          <X size={16} />
        </button>
      </div>

      <div className="results-panel-body">
        {loading && results.length === 0 && (
          <div className="results-loading"><Loader size={16} className="spin" /></div>
        )}

        {results.map((r, i) => (
          <div key={i} className="results-item" onClick={() => {
            window.dispatchEvent(new CustomEvent('open-doc-panel', {
              detail: { doc_id: r.doc_id, title: r.title }
            }))
          }}>
            <span className="results-item-title">{r.title}</span>
            {r.meta && <span className="results-item-meta">{r.meta}</span>}
            <a href={r.url} target="_blank" rel="noreferrer"
               className="results-item-ext" title="Lex.uz da ochish"
               onClick={e => e.stopPropagation()}>
              <ExternalLink size={11} />
            </a>
          </div>
        ))}

        {results.length > 0 && hasMore && (
          <button className="results-load-more" onClick={loadMore} disabled={loading}>
            {loading
              ? <Loader size={13} className="spin" />
              : `Ko'proq ko'rish (${results.length} / ${totalFound.toLocaleString()})`}
          </button>
        )}

        {!loading && results.length === 0 && (
          <p className="results-empty">Natija topilmadi</p>
        )}
      </div>
    </div>
  )
}

function DocPanel({ doc_id, title, summary, onClose }) {
  const lexUrl = `https://lex.uz/uz/docs/${doc_id}`

  return (
    <div className="results-panel">
      <div className="results-panel-header">
        <span className="results-panel-title">{title || doc_id}</span>
        <a className="results-panel-ext" href={lexUrl} target="_blank" rel="noreferrer" title="Lex.uz da ochish">
          <ExternalLink size={14} />
        </a>
        <button className="results-panel-close" onClick={onClose} title="Yopish">
          <X size={16} />
        </button>
      </div>

      <div className="results-panel-body">
        {summary ? (
          <div className="doc-summary">
            <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]}>
              {summary}
            </ReactMarkdown>
          </div>
        ) : (
          <p className="results-empty">Xulosa mavjud emas</p>
        )}
      </div>
    </div>
  )
}

export default function SidePanel({ panel, onClose }) {
  if (!panel) return null
  if (panel.type === 'doc') {
    return <DocPanel key={panel._id} doc_id={panel.doc_id} title={panel.title} summary={panel.summary} onClose={onClose} />
  }
  return <SearchPanel key={panel._id} query={panel.query} initialResults={panel.results} onClose={onClose} />
}
