
import type { ReactNode } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'

import Login from './pages/Login'
import Register from './pages/Register'

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user ? children : <Navigate to="/" replace />
}

function GuestOnlyRoute({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user ? <Navigate to="/chat" replace /> : children
}

function App() {
  const { loading } = useAuth()

  if (loading) {
    return (
      <main className="flex min-h-dvh items-center justify-center bg-[#111713] text-[#F5F3E9]">
        <p className="text-sm text-[#89958A]">Loading your account...</p>
      </main>
    )
  }

  return (
    <Routes>
      <Route path="/" element={<GuestOnlyRoute><Login /></GuestOnlyRoute>} />
      <Route path="/register" element={<GuestOnlyRoute><Register /></GuestOnlyRoute>} />

      {/* We'll implement this page next */}
      <Route path="/chat" element={<ProtectedRoute><div>Chat dashboard coming soon!</div></ProtectedRoute>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
