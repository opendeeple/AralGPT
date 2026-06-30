import { Component } from 'react'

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
        <div style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          height: '100dvh',
          gap: '1rem',
          background: 'var(--background)',
          color: 'var(--foreground)',
          padding: '2rem',
          textAlign: 'center',
        }}>
          <p style={{ color: 'var(--destructive)', fontSize: '0.9375rem' }}>
            Nimadir noto&apos;g&apos;ri ketdi.
          </p>
          <pre style={{
            background: 'var(--card)',
            padding: '0.75rem 1rem',
            borderRadius: 'var(--radius)',
            fontSize: '0.75rem',
            color: 'var(--muted-foreground)',
            maxWidth: '40rem',
            overflow: 'auto',
            textAlign: 'left',
          }}>
            {this.state.error.message}
          </pre>
          <button
            onClick={() => this.setState({ error: null })}
            style={{
              background: 'var(--primary)',
              color: 'var(--background)',
              border: 'none',
              borderRadius: 'var(--radius)',
              padding: '0.5rem 1.25rem',
              fontSize: '0.875rem',
              cursor: 'pointer',
            }}
          >
            Qayta urinish
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
