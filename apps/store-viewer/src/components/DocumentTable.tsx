import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Trash2Icon } from 'lucide-react'

import type { DocumentSummary } from '@/types'
import { deleteDocument } from '@/lib/api'
import { toastError, toastSuccess } from '@/lib/toast'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

interface DocumentTableProps {
  documents: DocumentSummary[]
  onDeleted: (docId: string) => void
}

export function DocumentTable({ documents, onDeleted }: DocumentTableProps) {
  const [deletingId, setDeletingId] = useState<string | null>(null)

  async function handleDelete(docId: string) {
    setDeletingId(docId)
    try {
      await deleteDocument(docId)
      toastSuccess("Hujjat o'chirildi")
      onDeleted(docId)
    } catch (e) {
      toastError(e instanceof Error ? e.message : "Hujjat o'chirilmadi")
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Hujjat</TableHead>
          <TableHead>Kategoriya</TableHead>
          <TableHead>Amal qilish davri</TableHead>
          <TableHead>Holat</TableHead>
          <TableHead>Chunklar</TableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {documents.map((doc) => (
          <TableRow key={doc.doc_id}>
            <TableCell>
              <Link to={`/documents/${encodeURIComponent(doc.doc_id)}`} className="text-primary hover:underline">
                {doc.doc_title || doc.doc_id}
              </Link>
            </TableCell>
            <TableCell>{doc.category}</TableCell>
            <TableCell className="text-muted-foreground">{doc.validity || '—'}</TableCell>
            <TableCell>
              <Badge variant="secondary">{doc.status}</Badge>
            </TableCell>
            <TableCell>{doc.chunk_count}</TableCell>
            <TableCell>
              <AlertDialog>
                <AlertDialogTrigger asChild>
                  <Button variant="destructive" size="icon-sm" disabled={deletingId === doc.doc_id}>
                    <Trash2Icon />
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>Hujjatni o&apos;chirish</AlertDialogTitle>
                    <AlertDialogDescription>
                      "{doc.doc_title || doc.doc_id}" hujjatining barcha chunklari ({doc.chunk_count} ta)
                      o&apos;chiriladi. Bu amalni ortga qaytarib bo&apos;lmaydi.
                    </AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>Bekor qilish</AlertDialogCancel>
                    <AlertDialogAction onClick={() => handleDelete(doc.doc_id)}>O&apos;chirish</AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
