import { useRef, type ChangeEvent } from 'react'
import { Paperclip } from 'lucide-react'
import { Button } from '@/components/ui/button'

interface FileUploadProps {
  onFile: (file: File) => void
  disabled?: boolean
}

export default function FileUpload({ onFile, disabled }: FileUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null)

  function handleChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (file) {
      onFile(file)
      e.target.value = ''
    }
  }

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={handleChange}
      />
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="size-7 shrink-0 rounded-full text-muted-foreground hover:text-foreground"
        onClick={() => inputRef.current?.click()}
        disabled={disabled}
        title="Rasm biriktirish"
        aria-label="Rasm biriktirish"
      >
        <Paperclip size={16} />
      </Button>
    </>
  )
}
