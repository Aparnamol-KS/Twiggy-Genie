import { useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

const navigation = [
  { label: 'AI Chat', to: '/chat', icon: '✦' },
  { label: 'Explore', to: '/explore', icon: '⌕' },
  { label: 'My Cart', to: '/cart', icon: '◌' },
  { label: 'My Orders', to: '/orders', icon: '▤' },
  { label: 'My Profile', to: '/profile', icon: '◉' },
]

export default function DashboardLayout() {
  const { user, logout } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)

  const links = navigation.map(({ label, to, icon }) => (
    <NavLink
      key={to}
      to={to}
      onClick={() => setMenuOpen(false)}
      className={({ isActive }) => `flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-semibold transition ${isActive ? 'bg-[#B9E769]/15 text-[#B9E769]' : 'text-[#A6B0A5] hover:bg-white/5 hover:text-[#F5F3E9]'}`}
    >
      <span className="w-5 text-center text-lg" aria-hidden="true">{icon}</span>{label}
    </NavLink>
  ))

  return (
    <div className="min-h-dvh bg-[#111713] text-[#F5F3E9]">
      <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/10 bg-[#111713]/95 px-5 py-4 backdrop-blur md:hidden">
        <Link to="/chat" className="font-heading text-2xl font-extrabold tracking-tight">twiggy<span className="text-[#B9E769]">.</span></Link>
        <button type="button" aria-expanded={menuOpen} aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'} onClick={() => setMenuOpen(!menuOpen)} className="rounded-xl border border-white/10 px-3 py-2 text-sm text-[#B9E769]">{menuOpen ? 'Close' : 'Menu'}</button>
      </header>
      {menuOpen && <nav aria-label="Main navigation" className="fixed inset-x-0 top-[65px] z-20 border-b border-white/10 bg-[#19221B] p-4 shadow-xl md:hidden">{links}<div className="mt-3 border-t border-white/10 px-4 pt-4"><p className="truncate text-sm font-semibold">{user?.name || 'Twiggy member'}</p><p className="mt-1 truncate text-xs text-[#89958A]">{user?.email || ''}</p><button type="button" onClick={logout} className="mt-3 text-sm text-[#A6B0A5] hover:text-[#B9E769]">Log out</button></div></nav>}

      <aside className="fixed inset-y-0 left-0 hidden w-64 flex-col border-r border-white/10 bg-[#151D17] px-5 py-7 md:flex">
        <Link to="/chat" className="mb-12 px-3 font-heading text-3xl font-extrabold tracking-tight">twiggy<span className="text-[#B9E769]">.</span></Link>
        <p className="mb-3 px-4 text-[11px] font-bold tracking-[0.2em] text-[#667267]">YOUR SPACE</p>
        <nav aria-label="Main navigation" className="space-y-1">{links}</nav>
        <div className="mt-auto border-t border-white/10 pt-5">
          <p className="truncate px-3 font-semibold">{user?.name || 'Twiggy member'}</p>
          <p className="mt-1 truncate px-3 text-xs text-[#89958A]">{user?.email || ''}</p>
          <button type="button" onClick={logout} className="mt-4 w-full rounded-xl px-3 py-2 text-left text-sm text-[#A6B0A5] transition hover:bg-white/5 hover:text-[#F5F3E9]">Log out</button>
        </div>
      </aside>

      <div className="md:pl-64">
        <div className="hidden h-[73px] items-center justify-end border-b border-white/10 px-8 md:flex">
          <div className="mr-5 text-right"><p className="text-sm font-semibold">{user?.name || 'Twiggy member'}</p><p className="text-xs text-[#89958A]">{user?.email || ''}</p></div>
          <button type="button" onClick={logout} className="rounded-xl border border-white/10 px-4 py-2 text-sm text-[#A6B0A5] transition hover:border-[#B9E769]/40 hover:text-[#B9E769]">Log out</button>
        </div>
        <main className="mx-auto w-full max-w-7xl px-5 py-8 sm:px-8 lg:px-10"><Outlet /></main>
      </div>
    </div>
  )
}
