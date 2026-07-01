import { Component } from 'react'

import { Button } from '@/components/ui/button'

export default class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('ErrorBoundary caught:', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex h-dvh flex-col items-center justify-center gap-4 bg-background p-8 text-center text-foreground">
          <p className="text-[0.9375rem] text-destructive">
            Nimadir noto&apos;g&apos;ri ketdi.
          </p>
          <pre className="max-w-160 overflow-auto rounded-md bg-card p-3 text-left text-xs text-muted-foreground">
            {this.state.error.message}
          </pre>
          <Button onClick={() => this.setState({ error: null })}>Qayta urinish</Button>
        </div>
      )
    }
    return this.props.children
  }
}
