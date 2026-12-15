import { lazy, StrictMode, Suspense, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { Landing } from './landing/Landing'
import { useRoute } from './route'
import { AppProvider } from './state'

// The application code is only fetched when someone opens /app: the home page stays light.
const App = lazy(() => import('./App').then((m) => ({ default: m.App })))

function Root() {
  const route = useRoute()
  useEffect(() => {
    if (route === 'app') document.title = 'FundFit: the application'
  }, [route])
  return (
    <AppProvider>
      {route === 'app' ? (
        <Suspense fallback={<p role="status" className="m-6 text-text-2">Loading the application…</p>}>
          <App />
        </Suspense>
      ) : (
        <Landing />
      )}
    </AppProvider>
  )
}

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(
    <StrictMode>
      <Root />
    </StrictMode>,
  )
}
