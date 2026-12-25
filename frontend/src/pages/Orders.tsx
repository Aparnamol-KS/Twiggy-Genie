import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { cancelOrder, getApiErrorMessage, getOrders, trackOrder } from '../services/api'
import type { OrderResponse, OrderTrackingResponse } from '../services/api'

const DELIVERY_STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
const CANCELLABLE_STATUSES = ['PLACED', 'ACCEPTED', 'PREPARING']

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

function OrderCard({ order, token, onOrderUpdated }: {
  order: OrderResponse
  token: string | null
  onOrderUpdated: (orderId: string, tracking: OrderTrackingResponse) => void
}) {
  const [tracking, setTracking] = useState<OrderTrackingResponse | null>(null)
  const [trackingLoading, setTrackingLoading] = useState(false)
  const [trackingError, setTrackingError] = useState('')
  const [cancelLoading, setCancelLoading] = useState(false)
  const [cancelError, setCancelError] = useState('')
  const currentStatus = tracking?.status ?? order.status
  const canCancel = CANCELLABLE_STATUSES.includes(currentStatus)
  const etaAvailable = tracking ? tracking.eta_available : order.eta_available
  const etaMinutes = tracking ? tracking.eta_minutes : order.eta_minutes
  const stageIndex = DELIVERY_STAGES.indexOf(currentStatus)

  async function refreshTracking() {
    if (!token) {
      setTrackingError('Your session has expired. Please sign in again.')
      return
    }
    setTrackingLoading(true)
    setTrackingError('')
    try {
      const latest = await trackOrder(token, order.id)
      setTracking(latest)
      onOrderUpdated(order.id, latest)
    } catch (error) {
      setTrackingError(getApiErrorMessage(error))
    } finally {
      setTrackingLoading(false)
    }
  }

  async function handleCancel() {
    if (!token || !canCancel || cancelLoading) return
    if (!window.confirm('Cancel this order? This action cannot be undone.')) return

    setCancelLoading(true)
    setCancelError('')
    setTrackingError('')
    try {
      const cancelled = await cancelOrder(token, order.id)
      setTracking(cancelled)
      onOrderUpdated(order.id, cancelled)
      try {
        const latest = await trackOrder(token, order.id)
        setTracking(latest)
        onOrderUpdated(order.id, latest)
      } catch (refreshError) {
        setTrackingError(`Order cancelled. Tracking refresh failed: ${getApiErrorMessage(refreshError)}`)
      }
    } catch (error) {
      setCancelError(getApiErrorMessage(error))
    } finally {
      setCancelLoading(false)
    }
  }

  return (
    <article className="rounded-3xl border border-white/10 bg-[#202A22] p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/10 pb-4">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-[#89958A]">Order {order.order_number || order.id}</p>
          <p className="mt-1 break-all text-xs text-[#667267]">ID: {order.id}</p>
        </div>
        <span className={`rounded-full px-3 py-1.5 text-xs font-bold ${statusClasses(currentStatus)}`}>{currentStatus.replaceAll('_', ' ')}</span>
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
          <p className="mt-3 text-xs text-[#89958A]">Estimated arrival: <span className="font-semibold text-[#A6B0A5]">{etaAvailable && etaMinutes !== null ? formatDeliveryTime(etaMinutes) : 'Unavailable'}</span></p>
        </div>
        <p className="font-heading text-lg font-bold">Total <span className="ml-2 text-[#B9E769]">₹{order.total_amount.toFixed(2)}</span></p>
      </div>

      <div className="mt-5 rounded-2xl border border-white/10 bg-[#111713]/50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs font-bold uppercase tracking-wide text-[#89958A]">Order tracking</p>
          <button type="button" disabled={trackingLoading || cancelLoading} onClick={() => void refreshTracking()} className="rounded-lg border border-white/10 px-3 py-2 text-xs font-semibold text-[#B9E769] transition hover:bg-white/5 disabled:cursor-wait disabled:opacity-50">
            {trackingLoading ? 'Refreshing...' : tracking ? 'Refresh tracking' : 'Track order'}
          </button>
        </div>

        {currentStatus === 'CANCELLED' ? (
          <p className="mt-3 rounded-xl bg-white/5 px-3 py-3 text-sm text-[#A6B0A5]">This order was cancelled and will not continue to delivery.</p>
        ) : (
          <ol aria-label="Delivery progress" className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
            {DELIVERY_STAGES.map((stage, index) => {
              const complete = stageIndex >= index
              return (
                <li key={stage} className={`rounded-xl border px-2 py-2.5 text-center text-[11px] font-semibold leading-4 ${complete ? 'border-[#B9E769]/30 bg-[#B9E769]/10 text-[#B9E769]' : 'border-white/10 text-[#667267]'}`}>
                  <span className="mb-1 block text-xs">{complete ? '✓' : '○'}</span>{stage.replaceAll('_', ' ')}
                </li>
              )
            })}
          </ol>
        )}

        {trackingError && <p role="alert" className="mt-3 text-sm leading-5 text-[#F2A65A]">{trackingError}</p>}
        {cancelError && <p role="alert" className="mt-3 text-sm leading-5 text-[#F2A65A]">Cancellation failed: {cancelError}</p>}
        {canCancel && <button type="button" disabled={cancelLoading || trackingLoading} onClick={() => void handleCancel()} className="mt-4 rounded-lg border border-[#F2A65A]/30 px-3 py-2 text-xs font-semibold text-[#F2A65A] transition hover:bg-[#F2A65A]/10 disabled:cursor-wait disabled:opacity-50">{cancelLoading ? 'Cancelling...' : 'Cancel order'}</button>}
      </div>
    </article>
  )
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

  function updateOrder(orderId: string, latest: OrderTrackingResponse) {
    setOrders((current) => current.map((order) => order.id === orderId ? {
      ...order,
      status: latest.status,
      eta_minutes: latest.eta_minutes,
      eta_available: latest.eta_available,
    } : order))
  }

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
          {orders.map((order) => <OrderCard key={order.id} order={order} token={token} onOrderUpdated={updateOrder} />)}
        </section>
      )}
    </div>
  )
}
