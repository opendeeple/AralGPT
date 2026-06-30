export default function MediaPreview({ media, onRemove }) {
  if (!media || media.length === 0) return null

  return (
    <div className="media-preview-strip">
      {media.map((item, i) => {
        const src = item.type === 'image' ? item.data_url : item.frames?.[0]
        return (
          <div key={i} className="preview-thumb">
            <img src={src} alt={item.filename} />
            {item.type === 'video' && (
              <span className="preview-badge">&#127916;</span>
            )}
            <button
              className="preview-remove"
              onClick={() => onRemove(i)}
              title="Remove"
            >
              &times;
            </button>
          </div>
        )
      })}
    </div>
  )
}
