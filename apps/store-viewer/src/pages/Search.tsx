import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeftIcon } from 'lucide-react'

import type { SearchResponse } from '@/types'
import { searchDocuments } from '@/lib/api'
import { toastError } from '@/lib/toast'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScoreBadge } from '@/components/ScoreBadge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

export default function Search() {
  const [q, setQ] = useState('')
  const [date, setDate] = useState('')
  const [result, setResult] = useState<SearchResponse | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!q.trim()) return
    setLoading(true)
    try {
      setResult(await searchDocuments(q, 12, date || undefined))
    } catch (err) {
      toastError(err instanceof Error ? err.message : 'Qidiruv bajarilmadi')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-8">
      <Link to="/" className="inline-flex w-fit items-center gap-1 text-sm text-primary hover:underline">
        <ArrowLeftIcon className="size-4" /> ortga
      </Link>
      <h1 className="font-heading text-lg font-medium">Semantik qidiruv</h1>

      <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-2">
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="masalan: yillik mehnat ta'tili muddati"
          className="max-w-xs flex-1"
          required
        />
        <Input
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          title="Shu sanada amalda bo'lgan hujjatlardan qidirish"
          className="w-auto"
        />
        <Button type="submit" disabled={loading}>
          Qidirish
        </Button>
      </form>

      {result && (
        <>
          <p className="text-sm text-muted-foreground">
            threshold = {result.threshold} — yashil ball undan yuqori (agentga uzatiladi), qizil — filtrlab
            tashlanadi.
          </p>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Ball</TableHead>
                <TableHead>Modda</TableHead>
                <TableHead>Matn</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.hits.map((hit) => (
                <TableRow key={hit.id}>
                  <TableCell>
                    <ScoreBadge score={hit.score} threshold={result.threshold} />
                  </TableCell>
                  <TableCell>
                    <Link
                      to={`/documents/${encodeURIComponent(hit.doc_id)}`}
                      className="text-primary hover:underline"
                    >
                      {hit.doc_title}
                    </Link>
                    <div className="text-xs text-muted-foreground">
                      {hit.article ? `${hit.article}-modda` : 'muqaddima'} {hit.article_title} · {hit.validity}
                    </div>
                  </TableCell>
                  <TableCell className="max-w-md text-sm">
                    {hit.text.slice(0, 400)}
                    {hit.text.length > 400 ? '…' : ''}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </>
      )}
    </div>
  )
}
