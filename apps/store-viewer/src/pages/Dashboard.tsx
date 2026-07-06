import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { SearchIcon } from 'lucide-react'

import type { DocumentSummary, StatsResponse } from '@/types'
import { getDocuments, getStats } from '@/lib/api'
import { toastError } from '@/lib/toast'
import { Button } from '@/components/ui/button'
import { StatCard } from '@/components/StatCard'
import { DocumentTable } from '@/components/DocumentTable'

export default function Dashboard() {
  const [stats, setStats] = useState<StatsResponse | null>(null)
  const [documents, setDocuments] = useState<DocumentSummary[] | null>(null)

  useEffect(() => {
    Promise.all([getStats(), getDocuments()])
      .then(([s, docs]) => {
        setStats(s)
        setDocuments(docs)
      })
      .catch((e) => toastError(e instanceof Error ? e.message : "Ma'lumotlar yuklanmadi"))
  }, [])

  function handleDeleted(docId: string) {
    setDocuments((docs) => docs?.filter((d) => d.doc_id !== docId) ?? null)
    getStats().then(setStats).catch(() => {})
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 p-8">
      <div className="flex items-center justify-between">
        <h1 className="font-heading text-lg font-medium">Lex vector store</h1>
        <Button asChild variant="outline">
          <Link to="/search">
            <SearchIcon /> Qidiruv
          </Link>
        </Button>
      </div>

      {stats && (
        <div className="flex flex-wrap gap-3">
          <StatCard label="hujjatlar" value={String(stats.doc_count)} />
          <StatCard label="chunklar" value={String(stats.chunk_count)} />
          {stats.categories.map((c) => (
            <StatCard key={c.name} label={c.name || '?'} value={String(c.count)} />
          ))}
          <StatCard label="diskda" value={`${(stats.disk_bytes / 1e6).toFixed(0)} MB`} />
        </div>
      )}

      <div>
        <h2 className="mb-2 font-heading text-sm font-medium text-muted-foreground">Hujjatlar</h2>
        {documents && <DocumentTable documents={documents} onDeleted={handleDeleted} />}
      </div>
    </div>
  )
}
