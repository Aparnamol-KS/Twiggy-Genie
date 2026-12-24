import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getCart, getApiErrorMessage, removeCartItem, updateCartItem } from '../services/api'
import type { CartResponse } from '../services/api'

export default function Cart() {
  const { token } = useAuth()
  const [cart, setCart] = useState<CartResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [updatingDish, setUpdatingDish] = useState<string | null>(null)
  const [notice, setNotice] = useState('')

  const refreshCart = useCallback(async (): Promise<boolean> => {
    if (!token) {
      setError('Your session has expired. Please sign in again.')
      setLoading(false)
      return false
    }
    try {
      const data = await getCart(token)
      setCart(data)
      setError('')
      return true
    } catch (loadError) {
      setError(getApiErrorMessage(loadError))
      return false
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => { void refreshCart() }, [refreshCart])

  async function mutate(dishId: string, action: () => Promise<CartResponse>, message: string) {
    if (!token) {
      setError('Your session has expired. Please sign in again.')
      return
    }
    setUpdatingDish(dishId)
    setError('')
    setNotice('')
    try {
      await action()
      if (await refreshCart()) setNotice(message)
    } catch (mutationError) {
      setError(getApiErrorMessage(mutationError))
    } finally {
      setUpdatingDish(null)
    }
  }

  if (loading) return <div role="status" className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-16 text-center text-sm text-[#89958A]">Loading your cart...</div>

  return (
    <div>
      <header className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">GOOD CHOICES, ALL IN ONE PLACE</p>
          <h1 className="mt-2 font-heading text-3xl font-extrabold tracking-tight sm:text-4xl">My Cart</h1>
          <p className="mt-2 text-sm text-[#89958A]">Review your picks and adjust quantities before checkout.</p>
        </div>
        <Link to="/explore" className="rounded-xl border border-white/10 px-4 py-2.5 text-sm font-semibold text-[#B9E769] transition hover:bg-white/5">＋ Add more dishes</Link>
      </header>

      {error && <div role="alert" className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-300/20 bg-red-950/20 px-4 py-3 text-sm text-red-100"><span>{error}</span><button type="button" onClick={() => { setLoading(true); void refreshCart() }} className="font-semibold text-[#B9E769]">Try again</button></div>}
      {notice && <p role="status" className="mb-5 rounded-2xl border border-[#B9E769]/20 bg-[#B9E769]/10 px-4 py-3 text-sm text-[#B9E769]">{notice}</p>}

      {!error && cart && cart.items.length === 0 ? (
        <section className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-14 text-center sm:py-20">
          <span aria-hidden="true" className="text-5xl">🛒</span>
          <h2 className="mt-5 font-heading text-2xl font-bold">Your cart is waiting</h2>
          <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-[#89958A]">Explore the menu and add something delicious to get started.</p>
          <Link to="/explore" className="mt-6 inline-flex rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486]">Explore restaurants</Link>
        </section>
      ) : cart && cart.items.length > 0 ? (
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
          <section aria-label="Cart items" className="space-y-4">
            {cart.items.map((item) => {
              const busy = updatingDish === item.dish_id
              return (
                <article key={item.dish_id} className="rounded-3xl border border-white/10 bg-[#202A22] p-5 sm:p-6">
                  <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2.5">
                        <span aria-label={item.veg_type === 'veg' ? 'Vegetarian' : item.veg_type === 'egg' ? 'Contains egg' : 'Non-vegetarian'} className={`h-3 w-3 shrink-0 rounded-full border-2 ${item.veg_type === 'veg' ? 'border-[#B9E769]' : 'border-[#F2A65A]'}`} />
                        <h2 className="font-heading text-lg font-bold">{item.name}</h2>
                      </div>
                      <p className="mt-2 text-sm text-[#89958A]">Unit price <span className="font-semibold text-[#F5F3E9]">₹{item.unit_price.toFixed(2)}</span></p>
                    </div>
                    <div className="flex items-center gap-2 self-start rounded-xl border border-white/10 bg-[#111713] p-1">
                      <button type="button" aria-label={`Decrease ${item.name} quantity`} disabled={busy || item.quantity <= 1} onClick={() => void mutate(item.dish_id, () => updateCartItem(token!, item.dish_id, item.quantity - 1), `${item.name} quantity updated.`)} className="h-9 w-9 rounded-lg text-lg text-[#A6B0A5] transition hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-40">−</button>
                      <span aria-live="polite" className="w-6 text-center text-sm font-semibold">{item.quantity}</span>
                      <button type="button" aria-label={`Increase ${item.name} quantity`} disabled={busy} onClick={() => void mutate(item.dish_id, () => updateCartItem(token!, item.dish_id, item.quantity + 1), `${item.name} quantity updated.`)} className="h-9 w-9 rounded-lg text-lg text-[#B9E769] transition hover:bg-white/5 disabled:opacity-40">+</button>
                    </div>
                  </div>
                  <div className="mt-5 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
                    <Detail label="Dietary type" value={item.veg_type === 'veg' ? 'Vegetarian' : item.veg_type === 'egg' ? 'Contains egg' : 'Non-vegetarian'} />
                    <Detail label="Allergens" value={item.allergens.length ? item.allergens.join(', ') : 'None listed'} />
                    <Detail label="Subtotal" value={`₹${item.subtotal.toFixed(2)}`} />
                  </div>
                  <div className="mt-5 flex items-center justify-between border-t border-white/10 pt-4">
                    <span className="text-xs text-[#89958A]">{busy ? 'Updating cart...' : `Item ${item.dish_id}`}</span>
                    <button type="button" disabled={busy} onClick={() => void mutate(item.dish_id, () => removeCartItem(token!, item.dish_id), `${item.name} removed from your cart.`)} className="rounded-lg px-3 py-2 text-sm font-semibold text-[#F2A65A] transition hover:bg-[#F2A65A]/10 disabled:opacity-50">Remove</button>
                  </div>
                </article>
              )
            })}
          </section>

          <aside className="rounded-3xl border border-white/10 bg-[#19221B] p-5 sm:p-6 lg:sticky lg:top-24">
            <p className="text-xs font-bold tracking-[0.18em] text-[#B9E769]">ORDER SUMMARY</p>
            <div className="mt-5 flex justify-between text-sm text-[#A6B0A5]"><span>Subtotal</span><span>₹{cart.subtotal.toFixed(2)}</span></div>
            <div className="mt-4 flex justify-between border-t border-white/10 pt-4 font-heading text-lg font-bold"><span>Total</span><span className="text-[#B9E769]">₹{cart.total.toFixed(2)}</span></div>
            <button type="button" disabled title="Checkout is coming soon" className="mt-6 w-full cursor-not-allowed rounded-xl bg-[#B9E769]/40 px-5 py-3.5 text-sm font-bold text-[#111713]/70">Checkout coming next</button>
            <p className="mt-3 text-center text-xs leading-5 text-[#89958A]">Checkout will be available in a future update.</p>
          </aside>
        </div>
      ) : null}
    </div>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl bg-[#111713]/70 p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#89958A]">{label}</p><p className="mt-1 break-words text-[#F5F3E9]">{value}</p></div>
}
