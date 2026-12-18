import { Link, NavLink, Route, Routes } from 'react-router'
import Accuracy from './pages/Accuracy'
import Home from './pages/Home'
import Job from './pages/Job'
import StudyPage from './pages/StudyPage'

export default function App() {
  const nav = ({ isActive }: { isActive: boolean }) => `text-[14px] ${isActive ? 'font-medium text-ink' : 'text-dim hover:text-ink'}`
  return (
    <div className="min-h-full">
      <header className="border-b border-grid bg-card">
        <div className="mx-auto flex max-w-[1400px] items-center gap-4 px-4 py-3 sm:gap-6 sm:px-5">
          <Link to="/" className="flex shrink-0 items-center gap-2">
            <img src="/favicon.svg" alt="" className="size-7" />
            <span className="text-[17px] font-bold tracking-tight">Protocol2Study</span>
          </Link>
          <nav className="flex gap-4 sm:gap-5">
            <NavLink end to="/" className={nav}>Protocols</NavLink>
            <NavLink to="/accuracy" className={nav}>Accuracy</NavLink>
          </nav>
          <a href="https://github.com/aniketkambli/protocol2study" className="ml-auto hidden text-[14px] text-dim hover:text-ink sm:block">Source code</a>
        </div>
      </header>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/study/:id" element={<StudyPage />} />
        <Route path="/job/:id" element={<Job />} />
        <Route path="/accuracy" element={<Accuracy />} />
      </Routes>
      <footer className="mx-auto max-w-[1400px] px-5 py-10 text-[13px] text-dim">
        Built by Aniket Kambli. Sample protocols are public documents from ClinicalTrials.gov. Extractions are drafts for human review, not validated study builds.
      </footer>
    </div>
  )
}
