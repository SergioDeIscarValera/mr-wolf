import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { Gate } from './components/Gate.tsx'
import { language } from './lib/i18n.ts'

// A keyboard on a phone must shrink the page, not push its top off the screen. Where the
// browser does not do that on being asked in the viewport tag, follow what is left visible.
const fit = () =>
  document.documentElement.style.setProperty('--screen', `${window.visualViewport?.height ?? window.innerHeight}px`)
window.visualViewport?.addEventListener('resize', fit)
fit()

// Readers for the blind and the browser itself ask the page what language it is in.
document.documentElement.lang = language()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Gate>{(logout, person) => <App key={person?.id} onLogout={logout} person={person} />}</Gate>
  </StrictMode>,
)
