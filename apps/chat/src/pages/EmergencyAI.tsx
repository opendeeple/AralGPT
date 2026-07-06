import { useRef, useState, type ChangeEvent, type DragEvent } from 'react'
import { Mic, FileText, Lock, Loader, AlertCircle, Paperclip, RefreshCw, ChevronDown, Copy, Check, type LucideIcon } from 'lucide-react'
import { useEmergencyAnalysis } from '../hooks/useEmergencyAnalysis'
import { Markdown, ReasoningBlock, ToolChip, LexResultsSection } from '../components/MessageBubble'
import AppHeader from '../components/AppHeader'
import { cn } from '@/lib/utils'
import { toastSuccess, toastError } from '@/lib/toast'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from '@/components/ui/collapsible'
import type { DocumentConclusion } from '../types'

type EmergencyAnalysis = ReturnType<typeof useEmergencyAnalysis>

const JUDGMENT_LABEL: Record<DocumentConclusion['judgment'], string> = {
  justified: 'Asoslangan',
  knowledge_gap: "Bilim yetishmovchiligi",
  concealment_suspected: 'Yashirish shubhasi',
}

const JUDGMENT_BADGE_VARIANT: Record<DocumentConclusion['judgment'], 'secondary' | 'outline' | 'destructive'> = {
  justified: 'secondary',
  knowledge_gap: 'outline',
  concealment_suspected: 'destructive',
}

function DocumentConclusionCard({ data }: { data: DocumentConclusion }) {
  const pct = Math.min(100, Math.max(0, data.offense_likelihood_percent))

  return (
    <div className="flex flex-col gap-4 text-[0.8125rem]">
      <div className="flex items-center gap-2">
        <Badge variant={JUDGMENT_BADGE_VARIANT[data.judgment]}>{JUDGMENT_LABEL[data.judgment]}</Badge>
      </div>

      <div>
        <h3 className="mb-1 text-xs font-semibold text-muted-foreground uppercase">Ish bo'yicha xulosa</h3>
        <p className="leading-relaxed whitespace-pre-wrap">{data.factual_recap}</p>
      </div>

      <div>
        <h3 className="mb-1 text-xs font-semibold text-muted-foreground uppercase">Baholash asosi</h3>
        <p className="leading-relaxed whitespace-pre-wrap">{data.judgment_reasoning}</p>
      </div>

      <div>
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-xs font-semibold text-muted-foreground uppercase">Huquqbuzarlik ehtimoli</h3>
          <span className="text-xs font-medium">{pct}%</span>
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-lex" style={{ width: `${pct}%` }} />
        </div>
      </div>

      {data.legal_basis.length > 0 && (
        <div>
          <h3 className="mb-1.5 text-xs font-semibold text-muted-foreground uppercase">Huquqiy asos</h3>
          <ul className="flex flex-col gap-2">
            {data.legal_basis.map((item, i) => (
              <li key={i} className="border-l-2 border-lex/35 pl-3">
                <p className="font-medium">
                  {item.document_title}
                  {item.article ? `, ${item.article}` : ''}
                </p>
                <p className="text-muted-foreground">{item.explanation}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-1 text-xs font-semibold text-muted-foreground uppercase">Yetishmayotgan tergov harakatlari</h3>
        {data.missing_investigative_steps.length === 0 ? (
          <p className="text-muted-foreground">Tergov to'liq — yetishmayotgan harakat aniqlanmadi.</p>
        ) : (
          <ul className="list-disc space-y-1 pl-4">
            {data.missing_investigative_steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

interface PanelHeaderProps {
  icon: LucideIcon
  title: string
  muted?: boolean
  done?: boolean
  onChangeFile?: () => void
}

function PanelHeader({ icon: Icon, title, muted, done, onChangeFile }: PanelHeaderProps) {
  return (
    <div className="flex items-center gap-2">
      <h2 className={cn('flex flex-1 items-center gap-1.5 text-sm font-semibold', muted && 'text-muted-foreground')}>
        <Icon size={15} /> {title}
      </h2>
      {done && (
        <>
          <Badge variant="secondary" className="gap-1">
            <Check size={11} /> Tugallandi
          </Badge>
          {onChangeFile && (
            <button
              type="button"
              onClick={onChangeFile}
              className="text-xs font-medium text-lex underline hover:text-lex"
            >
              Boshqa fayl
            </button>
          )}
        </>
      )}
    </div>
  )
}

interface StepUploadProps {
  accept: string
  label: string
  hint: string
  onFile: (file: File) => void
  disabled: boolean
}

function StepUpload({ accept, label, hint, onFile, disabled }: StepUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [isDragActive, setIsDragActive] = useState(false)

  function handleChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (file) onFile(file)
    e.target.value = ''
  }

  function handleDragEnter(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    if (!disabled) setIsDragActive(true)
  }

  function handleDragLeave(e: DragEvent<HTMLDivElement>) {
    if (!(e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget))) setIsDragActive(false)
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setIsDragActive(false)
    if (disabled) return
    const file = e.dataTransfer.files?.[0]
    if (file) onFile(file)
  }

  return (
    <div
      className={cn(
        'flex flex-col items-center gap-2 rounded-lg border border-dashed p-6 text-center transition-colors',
        isDragActive && 'border-primary bg-primary/5'
      )}
      onDragOver={(e) => e.preventDefault()}
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={handleChange}
        disabled={disabled}
      />
      <Button variant="secondary" size="sm" onClick={() => inputRef.current?.click()} disabled={disabled}>
        <Paperclip size={14} />
        {label}
      </Button>
      <p className="text-xs text-muted-foreground">{hint}</p>
    </div>
  )
}

function RawTextBlock({ icon: Icon, title, text }: { icon: LucideIcon; title: string; text: string }) {
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)

  function copy() {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
      toastSuccess('Nusxalandi')
    }).catch(() => toastError('Nusxalash amalga oshmadi'))
  }

  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      className="my-2 flex flex-col gap-1.5 border-l-2 border-lex/35 py-2 pl-3"
    >
      <div className="flex w-full items-center gap-1.5">
        <CollapsibleTrigger asChild>
          <button className="flex flex-1 cursor-pointer items-center gap-1.5 text-[0.6875rem] font-medium text-muted-foreground select-none hover:text-lex">
            <Icon size={11} />
            <span>{title}</span>
            <ChevronDown size={12} className={cn('ml-auto shrink-0 transition-transform', !open && '-rotate-90')} />
          </button>
        </CollapsibleTrigger>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label="Nusxalash"
          title="Nusxalash"
          className="shrink-0 text-muted-foreground hover:text-foreground"
          onClick={copy}
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
        </Button>
      </div>
      <CollapsibleContent className="flex flex-col gap-1.5">
        <span className="max-h-64 overflow-y-auto text-[0.8125rem] leading-relaxed whitespace-pre-wrap text-muted-foreground">
          {text}
        </span>
      </CollapsibleContent>
    </Collapsible>
  )
}

function AnalysisOutput({ state, onRetry }: { state: EmergencyAnalysis; onRetry: () => void }) {
  const showReasoning = !!state.thinking || (state.status === 'analyzing' && state.segments.length === 0)
  const isEmptyResult = state.status === 'done' && !state.hasConclusion

  return (
    <div className="mt-2 flex flex-col gap-2 text-base leading-relaxed text-foreground">
      {state.fileName && (
        <p className="flex items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
          <Paperclip size={12} /> {state.fileName}
        </p>
      )}
      {state.status === 'uploading' && (
        <p className="flex items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
          <Loader size={13} className="animate-spin" /> Yuklanmoqda…
        </p>
      )}
      {state.status === 'transcribing' && (
        <p className="flex items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
          <Loader size={13} className="animate-spin" /> Audio matnga aylantirilmoqda…
        </p>
      )}
      {state.status === 'extracting' && (
        <p className="flex items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
          <Loader size={13} className="animate-spin" /> Hujjat matni ajratib olinmoqda (vision)
          {state.extractProgress ? ` — ${state.extractProgress.page}/${state.extractProgress.total}-sahifa` : '…'}
        </p>
      )}

      {state.transcript && <RawTextBlock icon={Mic} title="Transkripsiya" text={state.transcript} />}
      {state.extractedText && <RawTextBlock icon={FileText} title="Hujjatdan ajratilgan matn" text={state.extractedText} />}

      {showReasoning && (
        <ReasoningBlock
          isActive={state.status === 'analyzing' && state.segments.length === 0}
          thinkingText={state.thinking}
        />
      )}

      {state.segments.map((seg, i) => {
        if (seg.type === 'tool_call') {
          return seg.name === 'lex'
            ? <LexResultsSection key={i} tc={seg} />
            : <ToolChip key={i} tc={seg} />
        }
        // Freeform 'text' segments are the model's internal draft when a
        // structured result is expected (see useEmergencyAnalysis.ts) — only
        // rendered here for steps that don't produce a `result` payload.
        return seg.type === 'text' && !state.result ? <Markdown key={i} text={seg.text} /> : null
      })}

      {state.result && <DocumentConclusionCard data={state.result} />}

      {state.status === 'error' && (
        <Alert variant="destructive">
          <AlertCircle size={14} />
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      )}

      {(state.status === 'error' || isEmptyResult) && (
        <div className="mt-1 flex items-center gap-3">
          {isEmptyResult && (
            <p className="text-[0.8125rem] text-muted-foreground">Xulosa olinmadi — model javob bermadi.</p>
          )}
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RefreshCw size={13} /> Qayta urinish
          </Button>
        </div>
      )}
    </div>
  )
}

function EmergencyAI() {
  const audio = useEmergencyAnalysis()
  const doc = useEmergencyAnalysis()
  const [skipAudio, setSkipAudio] = useState(false)

  const step1Done = audio.status === 'done' && audio.hasConclusion
  const step2Done = doc.status === 'done' && doc.hasConclusion
  const step2Unlocked = step1Done || skipAudio
  const busy = (s: EmergencyAnalysis) => s.status !== 'idle' && s.status !== 'done' && s.status !== 'error'

  function handleAudioFile(file: File) {
    audio.runAudioAnalysis(file)
  }

  function handleDocFile(file: File) {
    const audioContext = step1Done
      ? { transcript: audio.transcript, conclusion: audio.getConclusionText() }
      : null
    doc.runDocumentAnalysis(file, audioContext)
  }

  function handleReset() {
    audio.reset()
    doc.reset()
    setSkipAudio(false)
  }

  return (
    <div className="flex h-dvh flex-col">
      <AppHeader actionLabel="Yangi tahlil" onAction={handleReset} />

      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-5 overflow-y-auto p-6">
        <Card className="shrink-0 gap-3 p-5">
          <PanelHeader
            icon={Mic}
            title="1-qadam: Favqulodda chaqiruv audiosi"
            done={step1Done}
            onChangeFile={step1Done && doc.status === 'idle' ? audio.reset : undefined}
          />
          {audio.status === 'idle' && (
            <StepUpload
              accept="audio/*"
              label="Audio faylni tanlang"
              hint="yoki shu yerga tashlang (mp3, wav, m4a)"
              onFile={handleAudioFile}
              disabled={false}
            />
          )}
          {audio.status !== 'idle' && <AnalysisOutput state={audio} onRetry={audio.retry} />}
        </Card>

        <Card className="shrink-0 gap-3 p-5">
          <PanelHeader
            icon={step2Unlocked ? FileText : Lock}
            title="2-qadam: Inspektor xulosasi (PDF)"
            muted={!step2Unlocked}
            done={step2Done}
            onChangeFile={step2Done ? doc.reset : undefined}
          />
          {!step2Unlocked && (
            <p className="text-[0.8125rem] text-muted-foreground">
              Avval 1-qadamni yakunlang, yoki{' '}
              <button
                className="cursor-pointer text-lex underline disabled:cursor-not-allowed disabled:no-underline disabled:opacity-50"
                onClick={() => setSkipAudio(true)}
                disabled={busy(audio)}
              >
                faqat hujjatni tahlil qiling
              </button>.
            </p>
          )}
          {step2Unlocked && doc.status === 'idle' && (
            <StepUpload
              accept="application/pdf"
              label="PDF faylni tanlang"
              hint="yoki shu yerga tashlang"
              onFile={handleDocFile}
              disabled={false}
            />
          )}
          {step2Unlocked && doc.status !== 'idle' && <AnalysisOutput state={doc} onRetry={doc.retry} />}
        </Card>
      </div>
    </div>
  )
}

export default EmergencyAI
