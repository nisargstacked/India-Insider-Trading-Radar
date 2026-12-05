import React from 'react'
import ReactDOM from 'react-dom/client'
import LandingPage from './pages/LandingPage'
import './styles.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <LandingPage publicPreview onOpen={() => document.getElementById('local')?.scrollIntoView({ behavior: 'smooth' })} />
  </React.StrictMode>,
)
