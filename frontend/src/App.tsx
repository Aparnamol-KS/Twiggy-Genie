
import type { ReactNode } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'

import Login from './pages/Login'
import Register from './pages/Register'
import Explore from './pages/Explore'
import RestaurantDetails from './pages/RestaurantDetails'
import Cart from './pages/Cart'
import Checkout from './pages/Checkout'
import DashboardLayout from './components/DashboardLayout'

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

      <Route element={<ProtectedRoute><DashboardLayout /></ProtectedRoute>}>
        <Route path="/chat" element={<div className="rounded-3xl border border-white/10 bg-[#202A22] p-8"><p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">YOUR FOOD COMPANION</p><h1 className="mt-3 font-heading text-3xl font-extrabold">AI Chat</h1><p className="mt-2 text-sm text-[#89958A]">Your Genie chat is coming soon.</p></div>} />
        <Route path="/explore" element={<Explore />} />
        <Route path="/restaurants/:restaurantId" element={<RestaurantDetails />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/orders" element={<div className="rounded-3xl border border-white/10 bg-[#202A22] p-8"><h1 className="font-heading text-3xl font-extrabold">My Orders</h1><p className="mt-2 text-sm text-[#89958A]">Your orders are coming soon.</p></div>} />
        <Route path="/profile" element={<div className="rounded-3xl border border-white/10 bg-[#202A22] p-8"><h1 className="font-heading text-3xl font-extrabold">My Profile</h1><p className="mt-2 text-sm text-[#89958A]">Your profile is coming soon.</p></div>} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
