export default function MediaPreview({ media, onRemove }) {
  if (!media || media.length === 0) return null

  return (
    <div className="media-preview-strip">
      {media.map((item) => (
        <div key={item._id} className="preview-thumb">
          <img src={item.data_url} alt={item.filename} />
          <button
            className="preview-remove"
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
