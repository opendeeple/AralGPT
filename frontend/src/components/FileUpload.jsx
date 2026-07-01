import { useRef } from 'react'
import { Paperclip } from 'lucide-react'
import { Button } from '@/components/ui/button'

export default function FileUpload({ onFile, disabled }) {
  const inputRef = useRef(null)

  function handleChange(e) {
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
