import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import {
  approveWebsiteOrder,
  confirmHighValueOrder,
  getApiErrorMessage,
  getApiErrorStatus,
  placeOrder,
  previewOrder,
} from '../services/api'
import type { OrderPreviewResponse, OrderResponse } from '../services/api'

const HIGH_VALUE_THRESHOLD = 2000

function formatDeliveryTime(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const remainingMinutes = minutes % 60

  if (hours === 0) {
    return `${minutes} min`
  }

  if (remainingMinutes === 0) {
    return `${hours} hr`
  }

  return `${hours} hr ${remainingMinutes} min`
}

export default function Checkout() {
  const { token } = useAuth()
  const [preview, setPreview] = useState<OrderPreviewResponse | null>(null)
  const [order, setOrder] = useState<OrderResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [placementUncertain, setPlacementUncertain] = useState(false)

  const loadPreview = useCallback(async () => {
    if (!token) {
      setError('Your session has expired. Please sign in again.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    setPreview(null)
    try {
      setPreview(await previewOrder(token))
    } catch (previewError) {
      setError(getApiErrorMessage(previewError))
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => { void loadPreview() }, [loadPreview])

  async function handleConfirm() {
    if (!token || !preview || submitting || placementUncertain) return
    setSubmitting(true)
    setError('')
    let placementStarted = false
    try {
      await approveWebsiteOrder(token, preview.confirmation_id)
      if (preview.total > HIGH_VALUE_THRESHOLD) {
        await confirmHighValueOrder(token, preview.confirmation_id)
      }
      placementStarted = true
      const placedOrder = await placeOrder(token, preview.confirmation_id)
      setOrder(placedOrder)
    } catch (submitError) {
      const status = getApiErrorStatus(submitError)
      setError(getApiErrorMessage(submitError))
      // A network failure or server error may have happened after the order committed.
      // Lock this confirmation so the client cannot issue a duplicate placement.
      if (placementStarted && (status === null || status >= 500)) setPlacementUncertain(true)
    } finally {
      setSubmitting(false)
    }
  }

  if (order) return <OrderSuccess order={order} />

  if (loading) return <div role="status" className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-16 text-center text-sm text-[#89958A]">Preparing your order preview...</div>

  if (!preview) {
    return (
      <section className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-12 text-center">
        <p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">CHECKOUT</p>
        <h1 className="mt-3 font-heading text-2xl font-extrabold">We couldn’t prepare your preview</h1>
        <p role="alert" className="mx-auto mt-3 max-w-xl text-sm leading-6 text-[#A6B0A5]">{error || 'Your cart may be empty or unavailable.'}</p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <button type="button" onClick={() => void loadPreview()} className="rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713]">Try preview again</button>
          <Link to="/cart" className="rounded-xl border border-white/10 px-5 py-3 text-sm font-semibold text-[#B9E769]">Back to Cart</Link>
        </div>
      </section>
    )
  }

  const highValue = preview.total > HIGH_VALUE_THRESHOLD
  const expired = Date.parse(preview.expires_at) <= Date.now()

  return (
    <div className="mx-auto max-w-4xl">
      <Link to="/cart" className="inline-flex items-center gap-2 text-sm font-semibold text-[#B9E769] hover:text-[#D1F49A]">← Back to Cart</Link>
      <header className="mb-7 mt-5">
        <p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">FINAL REVIEW</p>
        <h1 className="mt-2 font-heading text-3xl font-extrabold tracking-tight sm:text-4xl">Order preview</h1>
        <p className="mt-2 text-sm text-[#89958A]">Check the items, delivery address and amount before you confirm.</p>
      </header>

      {error && <div role="alert" className="mb-5 rounded-2xl border border-red-300/20 bg-red-950/20 px-4 py-3 text-sm leading-6 text-red-100">{error}</div>}
      {placementUncertain && <div role="alert" className="mb-5 rounded-2xl border border-[#F2A65A]/30 bg-[#F2A65A]/10 px-4 py-4 text-sm leading-6 text-[#F5F3E9]">We couldn’t confirm whether the order was placed. To avoid a duplicate order, this preview is locked. Check <Link to="/orders" className="font-bold text-[#B9E769] underline">My Orders</Link> before taking any further action.</div>}

      {highValue && <div className="mb-5 rounded-2xl border border-[#F2A65A]/30 bg-[#F2A65A]/10 px-4 py-4 text-sm leading-6 text-[#F5F3E9]"><span className="font-bold text-[#F2A65A]">Additional approval required.</span> This order is over ₹2,000. When you press the confirmation button below, Twiggy will record your high-value approval and then submit the order.</div>}

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section aria-label="Preview items" className="space-y-3">
          {preview.items.map((item) => (
            <article key={item.dish_id} className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-white/10 bg-[#202A22] p-4 sm:p-5">
              <div className="min-w-0"><h2 className="font-heading font-bold">{item.dish_name}</h2><p className="mt-1 text-sm text-[#89958A]">{item.quantity} × ₹{item.unit_price.toFixed(2)}</p></div>
              <p className="font-semibold text-[#F5F3E9]">₹{item.subtotal.toFixed(2)}</p>
            </article>
          ))}
          <div className="rounded-2xl border border-white/10 bg-[#202A22] p-5">
            <p className="text-xs font-bold uppercase tracking-wide text-[#89958A]">Delivery address</p>
            <p className="mt-2 text-sm leading-6">{preview.delivery_address}</p>
          </div>
        </section>

        <aside className="rounded-3xl border border-white/10 bg-[#19221B] p-5 sm:p-6 lg:sticky lg:top-24">
          <p className="text-xs font-bold tracking-[0.18em] text-[#B9E769]">CONFIRMATION SUMMARY</p>
          <div className="mt-5 flex justify-between text-sm text-[#A6B0A5]"><span>Subtotal</span><span>₹{preview.subtotal.toFixed(2)}</span></div>
          <div className="mt-4 flex justify-between border-t border-white/10 pt-4 font-heading text-lg font-bold"><span>Total to confirm</span><span className="text-[#B9E769]">₹{preview.total.toFixed(2)}</span></div>
          <div className="mt-4 rounded-xl bg-[#111713]/70 p-3 text-xs leading-5 text-[#A6B0A5]">
            <p className="font-semibold text-[#F5F3E9]">Estimated delivery</p>
            <p className="mt-1">
              {preview.eta_available && preview.eta_minutes !== null
                ? `About ${formatDeliveryTime(preview.eta_minutes)}`
                : 'Delivery estimate unavailable'}
            </p>
          </div>
          {expired && <p role="alert" className="mt-4 text-sm text-[#F2A65A]">This preview has expired. Create a fresh preview to continue.</p>}
          <button type="button" disabled={submitting || expired || placementUncertain} onClick={() => void handleConfirm()} className="mt-5 w-full rounded-xl bg-[#B9E769] px-5 py-3.5 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] disabled:cursor-not-allowed disabled:opacity-50">
            {submitting ? (highValue ? 'Approving and placing...' : 'Placing your order...') : highValue ? `Approve and place order · ₹${preview.total.toFixed(2)}` : `Confirm and place order · ₹${preview.total.toFixed(2)}`}
          </button>
          <p className="mt-3 text-center text-xs leading-5 text-[#89958A]">Your order is placed only after you press this button.</p>
          {expired && <button type="button" onClick={() => void loadPreview()} className="mt-3 w-full rounded-xl border border-white/10 px-4 py-2.5 text-sm font-semibold text-[#B9E769]">Refresh preview</button>}
        </aside>
      </div>
    </div>
  )
}

function OrderSuccess({ order }: { order: OrderResponse }) {
  return (
    <section className="mx-auto max-w-3xl rounded-3xl border border-white/10 bg-[#202A22] p-6 sm:p-9">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#B9E769]/15 text-2xl text-[#B9E769]" aria-hidden="true">✓</div>
      <p className="mt-6 text-xs font-bold tracking-[0.2em] text-[#B9E769]">ORDER CONFIRMED</p>
      <h1 className="mt-2 font-heading text-3xl font-extrabold">Your order is on its way</h1>
      <p className="mt-2 text-sm text-[#89958A]">Order ID: <span className="break-all text-[#F5F3E9]">{order.id}</span></p>
      <div className="mt-7 space-y-3">
        {order.items.map((item, index) => <div key={`${item.dish_id}-${index}`} className="flex flex-wrap justify-between gap-3 rounded-xl bg-[#111713]/70 p-4 text-sm"><span>{item.dish_name} <span className="text-[#89958A]">× {item.quantity}</span></span><span>₹{item.subtotal.toFixed(2)}</span></div>)}
      </div>
      <div className="mt-5 flex justify-between border-t border-white/10 pt-4 font-heading text-lg font-bold"><span>Total</span><span className="text-[#B9E769]">₹{order.total_amount.toFixed(2)}</span></div>
      <div className="mt-4 rounded-xl border border-white/10 p-4 text-sm"><span className="text-[#89958A]">Estimated arrival: </span>{order.eta_available && order.eta_minutes !== null
        ? formatDeliveryTime(order.eta_minutes)
        : 'ETA unavailable'}</div>
      <div className="mt-7 flex flex-wrap gap-3">
        <Link to="/orders" className="rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486]">View My Orders</Link>
        <Link to="/explore" className="rounded-xl border border-white/10 px-5 py-3 text-sm font-semibold text-[#B9E769] transition hover:bg-white/5">Continue exploring</Link>
      </div>
    </section>
  )
}
