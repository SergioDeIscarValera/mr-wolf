import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { Gate } from './components/Gate.tsx'
import { language } from './lib/i18n.ts'

// Readers for the blind and the browser itself ask the page what language it is in.
document.documentElement.lang = language()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Gate>{(logout) => <App onLogout={logout} />}</Gate>
  </StrictMode>,
)
