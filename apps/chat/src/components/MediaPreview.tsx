import type { Media } from '../types'

interface MediaPreviewProps {
  media: Media[]
  onRemove: (id: string) => void
}

export default function MediaPreview({ media, onRemove }: MediaPreviewProps) {
  if (!media || media.length === 0) return null

  return (
    <div className="flex flex-wrap gap-2 pb-2.5">
      {media.map((item) => (
        <div key={item._id} className="relative h-14 w-18 shrink-0 overflow-hidden rounded-lg border">
          <img src={item.data_url} alt={item.filename} className="h-full w-full object-cover" />
          <button
            className="absolute top-0.5 right-0.5 flex size-4.5 items-center justify-center rounded-full bg-black/60 text-xs leading-none text-white hover:bg-destructive/85"
            onClick={() => onRemove(item._id)}
            title="O'chirish"
            aria-label={`${item.filename} ni o'chirish`}
          >
            &times;
          </button>
        </div>
      ))}
    </div>
  )
}
