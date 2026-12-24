import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { addCartItem, getRestaurantMenu } from '../services/api'
import type { DishDetails, RestaurantMenu } from '../services/api'

export default function RestaurantDetails() {
  const { restaurantId } = useParams<{ restaurantId: string }>()
  const { token } = useAuth()
  const [menu, setMenu] = useState<RestaurantMenu | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [quantities, setQuantities] = useState<Record<string, number>>({})
  const [addingDish, setAddingDish] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<Record<string, { type: 'success' | 'error'; message: string }>>({})

  useEffect(() => {
    if (!restaurantId) {
      setError('Restaurant was not found.')
      setLoading(false)
      return
    }
    let active = true
    setLoading(true)
    setError('')
    getRestaurantMenu(restaurantId)
      .then((data) => { if (active) setMenu(data) })
      .catch((loadError: unknown) => {
        if (active) setError(loadError instanceof Error ? loadError.message : 'Unable to load this menu.')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [restaurantId])

  async function handleAdd(dish: DishDetails) {
    if (!token) {
      setFeedback((current) => ({ ...current, [dish.id]: { type: 'error', message: 'Sign in again to add items to your cart.' } }))
      return
    }
    setAddingDish(dish.id)
    setFeedback((current) => ({ ...current, [dish.id]: { type: 'success', message: '' } }))
    try {
      const cart = await addCartItem(token, { dish_id: dish.id, quantity: quantities[dish.id] ?? 1 })
      const item = cart.items.find((entry) => entry.dish_id === dish.id)
      setFeedback((current) => ({ ...current, [dish.id]: { type: 'success', message: `Added to your cart. ${item?.quantity ?? quantities[dish.id] ?? 1} in cart.` } }))
    } catch (addError: unknown) {
      setFeedback((current) => ({ ...current, [dish.id]: { type: 'error', message: addError instanceof Error ? addError.message : 'Unable to add this dish.' } }))
    } finally {
      setAddingDish(null)
    }
  }

  if (loading) return <div role="status" className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-16 text-center text-sm text-[#89958A]">Loading restaurant and menu...</div>
  if (error || !menu) return (
    <section role="alert" className="rounded-3xl border border-red-300/20 bg-[#202A22] px-6 py-12 text-center">
      <p className="font-heading text-xl font-bold">We couldn't load this restaurant</p>
      <p className="mt-2 text-sm text-[#A6B0A5]">{error || 'Restaurant was not found.'}</p>
      <Link to="/explore" className="mt-6 inline-flex rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713]">Back to Explore</Link>
    </section>
  )

  const { restaurant, dishes } = menu
  return (
    <div>
      <Link to="/explore" className="inline-flex items-center gap-2 text-sm font-semibold text-[#B9E769] hover:text-[#D1F49A]">← Back to Explore</Link>
      <header className="relative mt-5 overflow-hidden rounded-3xl border border-white/10 bg-[#19221B] p-6 sm:p-9">
        <div className="absolute -right-12 -top-20 h-64 w-64 rounded-full border border-[#B9E769]/10" />
        <div className="absolute -right-3 -top-12 h-44 w-44 rounded-full border border-white/10" />
        <div className="relative">
          <div className="flex flex-wrap items-center gap-3">
            <span className="rounded-full border border-[#B9E769]/20 bg-[#B9E769]/10 px-3 py-1.5 text-xs font-semibold text-[#B9E769]">{restaurant.cuisine}</span>
            <span className={`rounded-full px-3 py-1.5 text-xs font-semibold ${restaurant.is_open ? 'bg-[#B9E769]/10 text-[#B9E769]' : 'bg-white/5 text-[#89958A]'}`}>{restaurant.is_open ? 'Open now' : 'Currently closed'}</span>
          </div>
          <h1 className="mt-5 font-heading text-3xl font-extrabold tracking-tight sm:text-4xl">{restaurant.name}</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-[#A6B0A5]">{restaurant.description}</p>
          <div className="mt-6 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <Info label="Location" value={restaurant.city} />
            <Info label="Rating" value={`★ ${restaurant.rating.toFixed(1)}`} />
            <Info label="Opening hours" value={restaurant.open_hours} />
            <Info label="Availability" value={restaurant.is_open ? 'Available now' : 'Not available now'} />
          </div>
        </div>
      </header>

      <div className="mb-5 mt-9 flex items-end justify-between gap-4">
        <div><p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">MADE FRESH FOR YOU</p><h2 className="mt-2 font-heading text-2xl font-extrabold">The menu</h2></div>
        <span className="text-sm text-[#89958A]">{dishes.length} dishes</span>
      </div>
      {dishes.length === 0 ? <div className="rounded-3xl border border-white/10 bg-[#202A22] p-10 text-center text-sm text-[#89958A]">No dishes are listed right now.</div> : (
        <div className="grid gap-4 lg:grid-cols-2">
          {dishes.map((dish) => {
            const quantity = quantities[dish.id] ?? 1
            const dishFeedback = feedback[dish.id]
            return (
              <article key={dish.id} className="rounded-3xl border border-white/10 bg-[#202A22] p-5 sm:p-6">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span aria-label={dish.veg_type === 'veg' ? 'Vegetarian' : 'Non-vegetarian'} className={`h-3 w-3 rounded-full border-2 ${dish.veg_type === 'veg' ? 'border-[#B9E769]' : 'border-[#F2A65A]'}`} />
                      <h3 className="font-heading text-lg font-bold">{dish.name}</h3>
                    </div>
                    <p className="mt-2 text-xl font-bold text-[#B9E769]">₹{dish.price.toFixed(2)}</p>
                  </div>
                  <div className="flex items-center gap-2 self-start rounded-xl border border-white/10 bg-[#111713] p-1">
                    <button type="button" aria-label={`Decrease ${dish.name} quantity`} disabled={quantity <= 1 || addingDish === dish.id} onClick={() => setQuantities((current) => ({ ...current, [dish.id]: quantity - 1 }))} className="h-9 w-9 rounded-lg text-lg text-[#A6B0A5] hover:bg-white/5 disabled:opacity-40">−</button>
                    <span aria-live="polite" className="w-5 text-center text-sm font-semibold">{quantity}</span>
                    <button type="button" aria-label={`Increase ${dish.name} quantity`} disabled={addingDish === dish.id} onClick={() => setQuantities((current) => ({ ...current, [dish.id]: quantity + 1 }))} className="h-9 w-9 rounded-lg text-lg text-[#B9E769] hover:bg-white/5 disabled:opacity-40">+</button>
                  </div>
                </div>
                <div className="mt-5 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
                  <Detail label="Food type" value={dish.veg_type === 'veg' ? 'Vegetarian' : dish.veg_type === 'egg' ? 'Contains egg' : 'Non-vegetarian'} />
                  <Detail label="Jain-friendly" value={dish.jain_friendly ? 'Yes' : 'No'} />
                  <Detail label="Spice level" value={`${dish.spice_level} / 5`} />
                  <Detail label="Preparation" value={`${dish.prep_minutes} min`} />
                  <Detail label="Allergens" value={dish.allergens.length ? dish.allergens.join(', ') : 'None listed'} />
                </div>
                <div className="mt-5 flex flex-col gap-3 border-t border-white/10 pt-4 sm:flex-row sm:items-center">
                  <button type="button" disabled={addingDish === dish.id} onClick={() => void handleAdd(dish)} className="rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] disabled:cursor-wait disabled:opacity-60">{addingDish === dish.id ? 'Adding...' : 'Add to Cart'}</button>
                  {dishFeedback && <p role={dishFeedback.type === 'error' ? 'alert' : 'status'} className={`text-sm ${dishFeedback.type === 'error' ? 'text-red-200' : 'text-[#B9E769]'}`}>{dishFeedback.message}</p>}
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}

function Info({ label, value }: { label: string; value: string }) {
  return <div className="rounded-2xl border border-white/10 bg-[#111713]/50 px-4 py-3"><p className="text-[11px] font-semibold uppercase tracking-wide text-[#89958A]">{label}</p><p className="mt-1 font-semibold text-[#F5F3E9]">{value}</p></div>
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl bg-[#111713]/70 p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#89958A]">{label}</p><p className="mt-1 break-words text-[#F5F3E9]">{value}</p></div>
}
