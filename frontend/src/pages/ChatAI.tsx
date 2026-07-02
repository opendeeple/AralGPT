import { useState, useEffect, useCallback, useRef } from 'react'
import { useChat } from '../hooks/useChat'
import { useFileUpload } from '../hooks/useFileUpload'
import ChatWindow from '../components/ChatWindow'
import InputArea from '../components/InputArea'
import SidePanel from '../components/SearchSheet'
import AppHeader from '../components/AppHeader'
import type { Media, PanelState } from '../types'

function ChatAI() {
  const { messages, sendMessage, retryMessage, editMessage, isStreaming, clearMessages } = useChat()
  const { media, isUploading, error: uploadError, addFile, removeMedia, clearMedia, clearError: clearUploadError } = useFileUpload()
  const [editText, setEditText] = useState('')
  const [panel, setPanel] = useState<PanelState | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function onSearch(e: WindowEventMap['open-search-sheet']) {
      setPanel({ type: 'search', query: e.detail.query, results: e.detail.results, _id: Date.now() })
    }
    function onDoc(e: WindowEventMap['open-doc-panel']) {
      setPanel({ type: 'doc', doc_id: e.detail.doc_id, title: e.detail.title, summary: e.detail.summary, _id: Date.now() })
    }
    window.addEventListener('open-search-sheet', onSearch)
    window.addEventListener('open-doc-panel', onDoc)
    return () => {
      window.removeEventListener('open-search-sheet', onSearch)
      window.removeEventListener('open-doc-panel', onDoc)
    }
  }, [])

  async function handleSend(text: string, attachedMedia: Media[]) {
    await sendMessage(text, attachedMedia)
    clearMedia()
  }

  const handleEditConsumed = useCallback(() => setEditText(''), [])

  function handleEdit(messageId: string) {
    const result = editMessage(messageId)
    if (result) setEditText(result.content)
  }

  return (
    <div className="flex h-dvh flex-col">
      <AppHeader
        actionLabel="Yangi suhbat"
        onAction={clearMessages}
        actionDisabled={messages.length === 0}
      />

      <div ref={containerRef} className="flex min-h-0 flex-1 flex-row overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <ChatWindow
            messages={messages}
            onRetry={retryMessage}
            onEdit={handleEdit}
            onExampleClick={(prompt) => handleSend(prompt, [])}
          />
          <div className="shrink-0 px-4 pt-2 pb-4">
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
          <SidePanel panel={panel} onClose={() => setPanel(null)} containerRef={containerRef} />
        )}
      </div>
    </div>
  )
}

export default ChatAI
