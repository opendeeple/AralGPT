import { useState, useEffect, useCallback } from 'react'
import { useChat } from './hooks/useChat'
import { useFileUpload } from './hooks/useFileUpload'
import ChatWindow from './components/ChatWindow'
import InputArea from './components/InputArea'
import SidePanel from './components/SearchSheet'
import './index.css'

function App() {
  const { messages, sendMessage, retryMessage, editMessage, isStreaming, clearMessages } = useChat()
  const { media, isUploading, error: uploadError, addFile, removeMedia, clearMedia, clearError: clearUploadError } = useFileUpload()
  const [editText, setEditText] = useState('')
  const [panel, setPanel] = useState(null) // { type: 'search', query, results } | { type: 'doc', doc_id, title }

  useEffect(() => {
    function onSearch(e) {
      setPanel({ type: 'search', query: e.detail.query, results: e.detail.results, _id: Date.now() })
    }
    function onDoc(e) {
      setPanel({ type: 'doc', doc_id: e.detail.doc_id, title: e.detail.title, summary: e.detail.summary, _id: Date.now() })
    }
    window.addEventListener('open-search-sheet', onSearch)
    window.addEventListener('open-doc-panel', onDoc)
    return () => {
      window.removeEventListener('open-search-sheet', onSearch)
      window.removeEventListener('open-doc-panel', onDoc)
    }
  }, [])

  async function handleSend(text, attachedMedia) {
    await sendMessage(text, attachedMedia)
    clearMedia()
  }

  const handleEditConsumed = useCallback(() => setEditText(''), [])

  function handleEdit(messageId) {
    const result = editMessage(messageId)
    if (result) setEditText(result.content)
  }

  return (
    <div className="app">
      <header className="app-header">
        <span className="header-title">AralGPT</span>
        <button
          className="clear-btn"
          onClick={clearMessages}
          disabled={messages.length === 0}
        >
          Yangi suhbat
        </button>
      </header>

      <div className="main-layout">
        <div className="chat-col">
          <ChatWindow
            messages={messages}
            onRetry={retryMessage}
            onEdit={handleEdit}
            onExampleClick={(prompt) => handleSend(prompt, [])}
          />
          <div className="footer" style={{ paddingTop: '0.5rem' }}>
            <InputArea
              onSend={handleSend}
              isStreaming={isStreaming}
              media={media}
              isUploading={isUploading}
              onFile={addFile}
              onRemoveMedia={removeMedia}
              editText={editText}
              onEditConsumed={handleEditConsumed}
              uploadError={uploadError}
              onClearUploadError={clearUploadError}
            />
          </div>
        </div>

        {panel && (
          <SidePanel panel={panel} onClose={() => setPanel(null)} />
        )}
      </div>
    </div>
  )
}

export default App
