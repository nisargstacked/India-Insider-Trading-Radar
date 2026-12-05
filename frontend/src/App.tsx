import { lazy, Suspense, useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import LandingPage from './pages/LandingPage'
import { api } from './lib/api'
import type { Overview } from './lib/types'

const Dashboard = lazy(() => import('./pages/Dashboard'))

export default function App() {
  const [screen, setScreen] = useState<'landing' | 'dashboard'>('landing')
  const [overview, setOverview] = useState<Overview | null>(null)
  useEffect(() => { api.overview().then(setOverview).catch(() => setOverview(null)) }, [])
  return (
    <AnimatePresence mode="wait">
      {screen === 'landing'
        ? <motion.div key="landing" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, y: -18 }} transition={{ duration: 0.32 }}><LandingPage overview={overview} onOpen={() => setScreen('dashboard')} /></motion.div>
        : <motion.div key="dashboard" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.34 }}><Suspense fallback={<div className="service-error">Opening your local dashboard…</div>}><Dashboard onHome={() => setScreen('landing')} /></Suspense></motion.div>}
    </AnimatePresence>
  )
}
