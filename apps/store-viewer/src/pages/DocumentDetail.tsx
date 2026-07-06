import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeftIcon, ExternalLinkIcon } from 'lucide-react'

import type { DocumentDetail as DocumentDetailData } from '@/types'
import { getDocument } from '@/lib/api'

export default function DocumentDetail() {
  const { docId } = useParams<{ docId: string }>()
  const [doc, setDoc] = useState<DocumentDetailData | null>(null)
  const [notFound, setNotFound] = useState(false)

  useEffect(() => {
    if (!docId) return
    setDoc(null)
    setNotFound(false)
    getDocument(docId).then(setDoc).catch(() => setNotFound(true))
  }, [docId])

  if (notFound) {
    return (
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 p-8">
        <p>Hujjat topilmadi.</p>
        <Link to="/" className="inline-flex w-fit items-center gap-1 text-primary hover:underline">
          <ArrowLeftIcon className="size-4" /> barcha hujjatlar
        </Link>
      </div>
    )
  }

  if (!doc) return null

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 p-8">
      <Link to="/" className="inline-flex w-fit items-center gap-1 text-sm text-primary hover:underline">
        <ArrowLeftIcon className="size-4" /> barcha hujjatlar
      </Link>
      <h1 className="font-heading text-lg font-medium">{doc.doc_title}</h1>
      <p className="flex items-center gap-3 text-sm text-muted-foreground">
        {doc.chunk_count} chunk
        {doc.url && (
          <a
            href={doc.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-primary hover:underline"
          >
            lex.uz da ochish <ExternalLinkIcon className="size-3.5" />
          </a>
        )}
      </p>
      <div className="flex flex-col gap-3">
        {doc.chunks.map((chunk) => (
          <div key={chunk.chunk_id} className="rounded-xl bg-card p-4 ring-1 ring-foreground/10">
            <div className="mb-2 text-xs text-muted-foreground">
              {chunk.chunk_id} · {chunk.article ? `${chunk.article}-modda` : 'muqaddima'}
              {chunk.chapter && ` · ${chunk.chapter}`}
            </div>
            <div className="whitespace-pre-wrap text-sm">{chunk.text}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
