import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getApiErrorMessage, getOrders } from '../services/api'
import type { OrderResponse } from '../services/api'

function formatDeliveryTime(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const remainingMinutes = minutes % 60

  if (hours === 0) return `${minutes} min`
  if (remainingMinutes === 0) return `${hours} hr`
  return `${hours} hr ${remainingMinutes} min`
}

function statusClasses(status: string): string {
  if (status === 'DELIVERED') return 'bg-[#B9E769]/10 text-[#B9E769]'
  if (status === 'CANCELLED') return 'bg-white/5 text-[#89958A]'
  return 'bg-[#F2A65A]/10 text-[#F2A65A]'
}

export default function Orders() {
  const { token } = useAuth()
  const [orders, setOrders] = useState<OrderResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadOrders = useCallback(async () => {
    if (!token) {
      setError('Your session has expired. Please sign in again.')
      setLoading(false)
      return
    }

    setLoading(true)
    setError('')
    try {
      setOrders(await getOrders(token))
    } catch (loadError) {
      setError(getApiErrorMessage(loadError))
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => { void loadOrders() }, [loadOrders])

  return (
    <div className="mx-auto max-w-4xl">
      <header className="mb-7">
        <p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">YOUR TABLE, YOUR TIMELINE</p>
        <h1 className="mt-2 font-heading text-3xl font-extrabold tracking-tight sm:text-4xl">My Orders</h1>
        <p className="mt-2 text-sm text-[#89958A]">Keep an eye on your latest orders and delivery estimates.</p>
      </header>

      {loading ? (
        <div role="status" className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-16 text-center text-sm text-[#89958A]">Loading your orders...</div>
      ) : error ? (
        <section className="rounded-3xl border border-red-300/20 bg-[#202A22] px-6 py-12 text-center">
          <h2 className="font-heading text-xl font-bold">We couldn’t load your orders</h2>
          <p role="alert" className="mx-auto mt-2 max-w-lg text-sm leading-6 text-[#A6B0A5]">{error}</p>
          <button type="button" onClick={() => void loadOrders()} className="mt-5 rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486]">Try again</button>
        </section>
      ) : orders.length === 0 ? (
        <section className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-14 text-center sm:py-20">
          <span aria-hidden="true" className="text-5xl">♧</span>
          <h2 className="mt-5 font-heading text-2xl font-bold">Your order story starts here</h2>
          <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-[#89958A]">Once you place an order, you’ll find its items and delivery details here.</p>
          <Link to="/explore" className="mt-6 inline-flex rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486]">Explore restaurants</Link>
        </section>
      ) : (
        <section aria-label="Your orders" className="space-y-4">
          {orders.map((order) => (
            <article key={order.id} className="rounded-3xl border border-white/10 bg-[#202A22] p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/10 pb-4">
                <div className="min-w-0">
                  <p className="text-xs font-semibold uppercase tracking-wide text-[#89958A]">Order {order.order_number || order.id}</p>
                  <p className="mt-1 break-all text-xs text-[#667267]">ID: {order.id}</p>
                </div>
                <span className={`rounded-full px-3 py-1.5 text-xs font-bold ${statusClasses(order.status)}`}>{order.status.replaceAll('_', ' ')}</span>
              </div>

              <ul className="mt-4 space-y-2.5" aria-label="Ordered dishes">
                {order.items.map((item, index) => (
                  <li key={`${item.dish_id}-${index}`} className="flex flex-wrap justify-between gap-2 text-sm">
                    <span className="text-[#F5F3E9]">{item.dish_name} <span className="text-[#89958A]">× {item.quantity}</span></span>
                    <span className="text-[#A6B0A5]">₹{item.subtotal.toFixed(2)}</span>
                  </li>
                ))}
              </ul>

              <div className="mt-5 grid gap-4 border-t border-white/10 pt-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
                <div>
                  <p className="text-xs font-bold uppercase tracking-wide text-[#89958A]">Delivery address</p>
                  <p className="mt-1 text-sm leading-6 text-[#F5F3E9]">{order.delivery_address}</p>
                  <p className="mt-3 text-xs text-[#89958A]">Estimated arrival: <span className="font-semibold text-[#A6B0A5]">{order.eta_available && order.eta_minutes !== null ? formatDeliveryTime(order.eta_minutes) : 'Unavailable'}</span></p>
                </div>
                <p className="font-heading text-lg font-bold">Total <span className="ml-2 text-[#B9E769]">₹{order.total_amount.toFixed(2)}</span></p>
              </div>
            </article>
          ))}
        </section>
      )}
    </div>
  )
}
