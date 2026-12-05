import { useEffect } from 'react'
import { ArrowDown, ArrowRight, ArrowUpRight, FileSearch2, Radar, Sparkles } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import Lenis from 'lenis'
import type { Overview } from '../lib/types'

export default function LandingPage({ onOpen, overview, publicPreview = false }: { onOpen: () => void; overview?: Overview | null; publicPreview?: boolean }) {
  const reduce = useReducedMotion()

  useEffect(() => {
    if (reduce) return
    const lenis = new Lenis({ autoRaf: true, anchors: true, lerp: 0.085 })
    return () => lenis.destroy()
  }, [reduce])

  const appear = reduce ? {} : { initial: { opacity: 0, y: 28 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true, amount: 0.2 }, transition: { duration: 0.75, ease: [0.22, 1, 0.36, 1] as const } }

  return (
    <main className="landing">
      <div className="landing-noise" aria-hidden="true" />
      <header className="landing-nav">
        <a className="wordmark" href="#top" aria-label="India Insider Radar home">
          <span className="wordmark-glyph"><Radar size={17} strokeWidth={2.2} /></span>
          <span>INSIDER<span className="wordmark-light">RADAR</span></span>
        </a>
        <nav className="landing-links" aria-label="Main navigation">
          <a href="#method">How it works</a>
          <a href="#local">Local by design</a>
        </nav>
        {publicPreview
          ? <a className="nav-cta" href="#local">Run locally <ArrowUpRight size={15} /></a>
          : <button className="nav-cta" onClick={onOpen}>Open radar <ArrowUpRight size={15} /></button>}
      </header>

      <section className="hero" id="top">
        <div className="hero-copy">
          <motion.h1
            initial={reduce ? false : { opacity: 0, y: 34 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.85, ease: [0.22, 1, 0.36, 1] }}
          >A clearer view<br />of insider activity<span className="hero-period">.</span></motion.h1>
          <motion.p
            initial={reduce ? false : { opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.16, duration: 0.7 }}
          >Review disclosed trades through transparent cluster rules, company context, and source evidence.</motion.p>
          <motion.div className="hero-actions" initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.35 }}>
            {publicPreview
              ? <a className="button-primary" href="#local">About the local dashboard <ArrowRight size={17} /></a>
              : <button className="button-primary" onClick={onOpen}>Open the radar <ArrowRight size={17} /></button>}
            <a className="button-quiet" href="#method">See how it works <ArrowDown size={15} /></a>
          </motion.div>
          <div className="hero-data-line">
            <span className="live-dot" />
            {publicPreview
              ? <span>Public landing page · your database is not connected</span>
              : overview
              ? <span>{overview.stats.records.toLocaleString()} disclosures in your local database</span>
              : <span>Local NSE and BSE disclosure research</span>}
          </div>
        </div>

        <motion.div className="orb-stage" aria-label="Abstract animated radar graphic"
          initial={reduce ? false : { opacity: 0, scale: 0.88, rotate: -8 }}
          animate={{ opacity: 1, scale: 1, rotate: 0 }}
          transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1] }}>
          <div className="orb-halo halo-one" />
          <div className="orb-halo halo-two" />
          <div className="orb-grid" />
          <div className="orb-ring ring-a" />
          <div className="orb-ring ring-b" />
          <div className="orb-ring ring-c" />
          <div className="orbit-path orbit-one"><span /></div>
          <div className="orbit-path orbit-two"><span /></div>
          <div className="orb-core"><div className="orb-core-glint" /><div className="orb-core-latitude" /></div>
          <div className="orb-crosshair crosshair-one" />
          <div className="orb-crosshair crosshair-two" />
          <div className="orb-label label-top"><span className="mini-dot cyan-dot" /> SOURCE DATA</div>
          <div className="orb-label label-bottom"><span className="mini-dot pink-dot" /> CLUSTER RULES</div>
          <div className="orbit-caption"><Sparkles size={13} /> SIGNAL / EVIDENCE / CONTEXT</div>
        </motion.div>
      </section>

      <div className="landing-ribbon" aria-hidden="true">
        <div className="ribbon-track"><span>NSE DISCLOSURES</span><i>✳</i><span>BSE DISCLOSURES</span><i>✳</i><span>TRANSPARENT RULES</span><i>✳</i><span>SOURCE EVIDENCE</span><i>✳</i><span>LOCAL DATABASE</span><i>✳</i><span>NSE DISCLOSURES</span><i>✳</i><span>BSE DISCLOSURES</span><i>✳</i></div>
      </div>

      <section className="method-section" id="method">
        <motion.div className="section-intro" {...appear}>
          <span className="section-index">01 / THE METHOD</span>
          <h2>From filings<br />to a reviewable signal.</h2>
          <p>The radar organizes public disclosures into a lead you can inspect, then keeps the original trail close at hand.</p>
        </motion.div>
        <div className="method-steps">
          {[
            { no: '01', icon: FileSearch2, title: 'Bring in filings', text: 'Import NSE and BSE CSVs, or fetch recent BSE disclosures from DalalOS.' },
            { no: '02', icon: Sparkles, title: 'Normalize the records', text: 'Standardize each row while preserving its source file and row location.' },
            { no: '03', icon: Radar, title: 'Apply the cluster rule', text: 'Find three or more people with net market purchases inside a rolling 30-day window.' },
          ].map((step, index) => (
            <motion.article className="method-step" key={step.no} {...appear} transition={{ ...appear.transition, delay: index * 0.1 }}>
              <div className="step-top"><span>{step.no}</span><step.icon size={19} strokeWidth={1.6} /></div>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
              <div className="step-line" />
            </motion.article>
          ))}
        </div>
      </section>

      <section className="local-section" id="local">
        <motion.div className="local-graphic" {...appear}>
          <div className="local-grid" />
          <div className="local-stack stack-back" />
          <div className="local-stack stack-front"><div className="stack-window"><span /><span /><span /></div><div className="stack-bars"><i /><i /><i /><i /><i /><i /><i /></div><div className="stack-scan" /></div>
          <div className="local-orbit" />
        </motion.div>
        <motion.div className="local-copy" {...appear}>
          <span className="section-index">02 / YOUR WORKSPACE</span>
          <h2>Your data stays<br />on your computer.</h2>
          <p>India Insider Radar runs locally. Imports are stored in your project database; the app does not send your records to a hosted dashboard.</p>
          {publicPreview
            ? <p className="public-preview-note">The full dashboard, imports, and disclosure data stay in the local app on your computer.</p>
            : <button className="button-primary button-dark" onClick={onOpen}>Explore your data <ArrowRight size={17} /></button>}
        </motion.div>
      </section>

      <footer className="landing-footer">
        <a className="wordmark" href="#top"><span className="wordmark-glyph"><Radar size={17} /></span><span>INSIDER<span className="wordmark-light">RADAR</span></span></a>
        <span>Signals to investigate. Evidence to verify.</span>
        <span className="footer-date">LOCAL / PRIVATE / REVIEWABLE</span>
      </footer>
    </main>
  )
}
