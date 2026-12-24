import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getRestaurants } from '../services/api'
import type { RestaurantSummary } from '../services/api'
import { useAuth } from '../context/AuthContext'

type OpenFilter = 'any' | 'open' | 'closed'

function Explore() {
  const { user } = useAuth()
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([])
  const [name, setName] = useState('')
  const [city, setCity] = useState(user?.city ?? '')
  const [cuisine, setCuisine] = useState('')
  const [availability, setAvailability] = useState<OpenFilter>('any')
  const [minRating, setMinRating] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    const params = {
      name: name.trim() || undefined,
      city: city || undefined,
      cuisine: cuisine || undefined,
      is_open: availability === 'any' ? undefined : availability === 'open',
      min_rating: minRating ? Number(minRating) : undefined,
      limit: 100,
      offset: 0,
    }
    getRestaurants(params)
      .then((data) => { if (active) setRestaurants(data) })
      .catch((loadError: unknown) => { if (active) setError(loadError instanceof Error ? loadError.message : 'Unable to load restaurants.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [name, city, cuisine, availability, minRating])

  const [allRestaurants, setAllRestaurants] = useState<RestaurantSummary[]>([])
  useEffect(() => {
    let active = true
    Promise.all([getRestaurants({ limit: 100, offset: 0 }), getRestaurants({ limit: 100, offset: 100 })])
      .then((pages) => { if (active) setAllRestaurants(pages.flat()) })
      .catch(() => { /* Filter choices remain available from the current result set. */ })
    return () => { active = false }
  }, [])

  const cities = useMemo(() => [...new Set(allRestaurants.map((item) => item.city))].sort(), [allRestaurants])
  const cuisines = useMemo(() => [...new Set(allRestaurants.map((item) => item.cuisine))].sort(), [allRestaurants])

  function clearFilters() {
    setName('')
    setCity('')
    setCuisine('')
    setAvailability('any')
    setMinRating('')
  }

  return (
    <div>
      <div className="mb-8 flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <p className="mb-3 text-xs font-bold tracking-[0.2em] text-[#B9E769]">GOOD FOOD, CLOSE BY</p>
          <h1 className="font-heading text-3xl font-extrabold tracking-tight sm:text-4xl">Explore restaurants</h1>
          <p className="mt-2 max-w-xl text-sm leading-6 text-[#89958A]">Find a new favourite around {user?.city || 'your city'}.</p>
        </div>
        <div className="rounded-2xl border border-[#B9E769]/20 bg-[#B9E769]/[0.06] px-5 py-3 text-sm text-[#A6B0A5]">
          <span className="font-heading text-xl font-bold text-[#B9E769]">{loading ? '—' : restaurants.length}</span><span className="ml-2">places to explore</span>
        </div>
      </div>

      <section aria-label="Restaurant filters" className="mb-8 rounded-3xl border border-white/10 bg-[#19221B] p-5 sm:p-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <label className="text-xs font-semibold text-[#A6B0A5]">Search by name
            <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Try a restaurant name" className="mt-2 w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#F5F3E9] outline-none placeholder:text-[#667267] focus:border-[#B9E769]" />
          </label>
          <label className="text-xs font-semibold text-[#A6B0A5]">City
            <select value={city} onChange={(event) => setCity(event.target.value)} className="mt-2 w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#F5F3E9] outline-none focus:border-[#B9E769]"><option value="">All cities</option>{cities.map((item) => <option key={item} value={item}>{item}</option>)}</select>
          </label>
          <label className="text-xs font-semibold text-[#A6B0A5]">Cuisine
            <select value={cuisine} onChange={(event) => setCuisine(event.target.value)} className="mt-2 w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#F5F3E9] outline-none focus:border-[#B9E769]"><option value="">All cuisines</option>{cuisines.map((item) => <option key={item} value={item}>{item}</option>)}</select>
          </label>
          <label className="text-xs font-semibold text-[#A6B0A5]">Availability
            <select value={availability} onChange={(event) => setAvailability(event.target.value as OpenFilter)} className="mt-2 w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#F5F3E9] outline-none focus:border-[#B9E769]"><option value="any">Open or closed</option><option value="open">Open now</option><option value="closed">Closed</option></select>
          </label>
          <label className="text-xs font-semibold text-[#A6B0A5]">Minimum rating
            <select value={minRating} onChange={(event) => setMinRating(event.target.value)} className="mt-2 w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#F5F3E9] outline-none focus:border-[#B9E769]"><option value="">Any rating</option><option value="3">3.0+</option><option value="3.5">3.5+</option><option value="4">4.0+</option><option value="4.5">4.5+</option></select>
          </label>
          <div className="flex items-end"><button type="button" onClick={clearFilters} className="w-full rounded-xl border border-white/10 px-4 py-3 text-sm font-semibold text-[#A6B0A5] transition hover:border-[#B9E769]/40 hover:text-[#B9E769]">Clear filters</button></div>
        </div>
      </section>

      {loading ? <div role="status" className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-14 text-center text-sm text-[#89958A]">Finding lovely places for you...</div> : error ? <div role="alert" className="rounded-3xl border border-red-300/20 bg-red-300/[0.06] px-6 py-10 text-center"><p className="font-semibold text-[#F5F3E9]">We couldn't load restaurants</p><p className="mt-2 text-sm text-[#A6B0A5]">{error}</p></div> : restaurants.length === 0 ? <div className="rounded-3xl border border-white/10 bg-[#202A22] px-6 py-14 text-center"><p className="text-3xl">✦</p><h2 className="mt-3 font-heading text-xl font-bold">No matches just yet</h2><p className="mt-2 text-sm text-[#89958A]">Try changing a filter to see more restaurants.</p><button type="button" onClick={clearFilters} className="mt-5 rounded-xl bg-[#B9E769] px-5 py-3 text-sm font-bold text-[#111713]">Clear filters</button></div> : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {restaurants.map((restaurant, index) => (
            <Link key={restaurant.id} to={`/restaurants/${restaurant.id}`} aria-label={`View ${restaurant.name} menu`} className="group block overflow-hidden rounded-3xl border border-white/10 bg-[#202A22] transition hover:-translate-y-0.5 hover:border-[#B9E769]/30 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#B9E769]">
              <div className={`relative flex h-36 items-end overflow-hidden bg-gradient-to-br ${index % 3 === 0 ? 'from-[#384C34] via-[#273A2A] to-[#17211A]' : index % 3 === 1 ? 'from-[#554331] via-[#342F24] to-[#19231C]' : 'from-[#364A42] via-[#25352D] to-[#18211A]'}`}>
                <div className="absolute -right-5 -top-12 h-36 w-36 rounded-full border border-white/10" /><div className="absolute -right-1 -top-7 h-24 w-24 rounded-full border border-white/10" />
                <span className="relative mb-4 ml-5 rounded-full border border-white/15 bg-[#111713]/60 px-3 py-1.5 text-xs font-semibold text-[#F5F3E9]">{restaurant.cuisine}</span>
                <span className="absolute right-4 top-4 rounded-full bg-[#111713]/75 px-3 py-1.5 text-xs font-semibold text-[#F5F3E9]">★ {restaurant.rating.toFixed(1)}</span>
              </div>
              <div className="p-5">
                <div className="flex items-start justify-between gap-3"><h2 className="font-heading text-lg font-bold leading-snug">{restaurant.name}</h2><span className={`mt-1 shrink-0 rounded-full px-2.5 py-1 text-[11px] font-semibold ${restaurant.is_open ? 'bg-[#B9E769]/10 text-[#B9E769]' : 'bg-white/5 text-[#89958A]'}`}>{restaurant.is_open ? 'Open now' : 'Closed'}</span></div>
                <p className="mt-2 text-xs text-[#89958A]">{restaurant.city} <span className="mx-1.5 text-[#667267]">·</span> {'₹'.repeat(restaurant.price_band)}</p>
                <p className="mt-4 line-clamp-3 min-h-[4.5rem] text-sm leading-6 text-[#A6B0A5]">{restaurant.description}</p>
                <div className="mt-5 flex items-center justify-between border-t border-white/10 pt-4 text-xs text-[#89958A]"><span>Hours</span><span className="text-right text-[#A6B0A5]">{restaurant.open_hours}</span></div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

export default Explore

