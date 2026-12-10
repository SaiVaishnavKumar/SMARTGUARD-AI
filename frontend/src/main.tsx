import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './index.css';

class AppErrorBoundary extends React.Component<React.PropsWithChildren, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <main role="alert" style={{ minHeight: '100vh', padding: '3rem', background: '#080d16', color: '#e2e8f0', fontFamily: 'system-ui, sans-serif' }}>
          <h1 style={{ color: '#fb7185' }}>SMARTGUARD AI could not start</h1>
          <p>The interface hit a startup error. Open the browser developer console for details, then redeploy the latest successful frontend build.</p>
          <pre style={{ whiteSpace: 'pre-wrap', color: '#fda4af' }}>{this.state.error.message}</pre>
          <button onClick={() => window.location.reload()} style={{ padding: '.65rem 1rem', borderRadius: '.5rem', cursor: 'pointer' }}>Reload app</button>
        </main>
      );
    }
    return this.props.children;
  }
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppErrorBoundary><App /></AppErrorBoundary>
  </React.StrictMode>
);
