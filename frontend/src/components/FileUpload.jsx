import { useRef } from 'react'
import { Paperclip } from 'lucide-react'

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
        style={{ display: 'none' }}
        onChange={handleChange}
      />
      <button
        className="icon-btn"
        onClick={() => inputRef.current?.click()}
        disabled={disabled}
        title="Rasm biriktirish"
        aria-label="Rasm biriktirish"
      >
        <Paperclip size={16} />
      </button>
    </>
  )
}
