import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useAuth } from '../context/AuthContext'
import type { Diet, ProfileUpdateData } from '../services/api'

const dietOptions: Array<{ value: Diet; label: string }> = [
  { value: 'veg', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-vegetarian' },
]

const allergenOptions = [
  ['dairy', 'Dairy'],
  ['gluten', 'Gluten'],
  ['soy', 'Soy'],
  ['peanut', 'Peanut'],
  ['tree_nut', 'Tree nuts'],
  ['egg', 'Egg'],
  ['shellfish', 'Shellfish'],
] as const

const inputClassName = 'w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#F5F3E9] outline-none transition placeholder:text-[#667267] focus:border-[#B9E769] disabled:cursor-not-allowed disabled:opacity-60'

export default function Profile() {
  const { user, updateProfile } = useAuth()
  const [name, setName] = useState(user?.name ?? '')
  const [city, setCity] = useState(user?.city ?? '')
  const [address, setAddress] = useState(user?.address ?? '')
  const [diet, setDiet] = useState<Diet>(user?.diet ?? 'veg')
  const [allergens, setAllergens] = useState<string[]>(user?.allergens ?? [])
  const [budget, setBudget] = useState(user?.budget == null ? '' : String(user.budget))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  useEffect(() => {
    if (!user) return
    setName(user.name ?? '')
    setCity(user.city)
    setAddress(user.address ?? '')
    setDiet(user.diet)
    setAllergens(user.allergens)
    setBudget(user.budget == null ? '' : String(user.budget))
  }, [user])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    setError('')
    setSuccess(false)
    setSaving(true)

    const data: ProfileUpdateData = {
      name,
      city,
      address,
      diet,
      allergens,
      budget: budget === '' ? null : Number(budget),
    }

    try {
      const savedUser = await updateProfile(data)
      setName(savedUser.name ?? '')
      setCity(savedUser.city)
      setAddress(savedUser.address ?? '')
      setDiet(savedUser.diet)
      setAllergens(savedUser.allergens)
      setBudget(savedUser.budget == null ? '' : String(savedUser.budget))
      setSuccess(true)
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : 'Unable to save your profile. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  function toggleAllergen(value: string, checked: boolean) {
    setAllergens((current) => checked
      ? [...current, value]
      : current.filter((allergen) => allergen !== value))
  }

  return (
    <section className="mx-auto max-w-3xl">
      <div className="mb-7">
        <p className="text-xs font-bold tracking-[0.2em] text-[#B9E769]">YOUR ACCOUNT</p>
        <h1 className="mt-2 font-heading text-3xl font-extrabold sm:text-4xl">My Profile</h1>
        <p className="mt-2 text-sm text-[#89958A]">Keep your details and food preferences up to date.</p>
      </div>

      <form onSubmit={handleSubmit} className="rounded-3xl border border-white/10 bg-[#202A22] p-5 shadow-xl shadow-black/10 sm:p-8">
        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label htmlFor="profile-name" className="mb-2 block text-sm font-medium">Full name</label>
            <input id="profile-name" type="text" value={name} onChange={(event) => setName(event.target.value)} required minLength={1} maxLength={120} autoComplete="name" className={inputClassName} />
          </div>
          <div>
            <label htmlFor="profile-email" className="mb-2 block text-sm font-medium">Email address</label>
            <input id="profile-email" type="email" value={user?.email ?? ''} readOnly aria-describedby="email-note" className={`${inputClassName} text-[#89958A]`} />
            <p id="email-note" className="mt-1.5 text-xs text-[#89958A]">Email address cannot be changed here.</p>
          </div>
          <div>
            <label htmlFor="profile-city" className="mb-2 block text-sm font-medium">City</label>
            <input id="profile-city" type="text" value={city} onChange={(event) => setCity(event.target.value)} required minLength={1} maxLength={100} autoComplete="address-level2" className={inputClassName} />
          </div>
          <div>
            <label htmlFor="profile-diet" className="mb-2 block text-sm font-medium">Dietary preference</label>
            <select id="profile-diet" value={diet} onChange={(event) => setDiet(event.target.value as Diet)} className={inputClassName}>
              {dietOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="profile-address" className="mb-2 block text-sm font-medium">Delivery address</label>
            <textarea id="profile-address" value={address} onChange={(event) => setAddress(event.target.value)} required minLength={1} maxLength={500} rows={3} autoComplete="street-address" className={`${inputClassName} resize-y`} />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="profile-budget" className="mb-2 block text-sm font-medium">Default budget (₹)</label>
            <input id="profile-budget" type="number" min="0" step="0.01" value={budget} onChange={(event) => setBudget(event.target.value)} className={inputClassName} />
            <p className="mt-1.5 text-xs text-[#89958A]">Leave blank to clear your default budget.</p>
          </div>
        </div>

        <fieldset className="mt-6 border-t border-white/10 pt-5">
          <legend className="text-sm font-medium">Allergens</legend>
          <p className="mt-1 text-xs text-[#89958A]">Select any ingredients you need Genie to avoid.</p>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
            {allergenOptions.map(([value, label]) => (
              <label key={value} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-white/10 bg-[#111713]/60 px-3 text-sm text-[#A6B0A5] transition hover:border-[#B9E769]/40 has-[:checked]:border-[#B9E769]/50 has-[:checked]:text-[#F5F3E9]">
                <input type="checkbox" value={value} checked={allergens.includes(value)} onChange={(event) => toggleAllergen(value, event.target.checked)} className="h-4 w-4 accent-[#B9E769]" />
                {label}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="mt-7 border-t border-white/10 pt-5">
          {error && <p role="alert" className="mb-4 rounded-xl border border-red-400/30 bg-red-400/10 px-4 py-3 text-sm text-red-200">{error}</p>}
          {success && <p role="status" className="mb-4 rounded-xl border border-[#B9E769]/30 bg-[#B9E769]/10 px-4 py-3 text-sm text-[#D9F5A5]">Profile saved successfully.</p>}
          <button type="submit" disabled={saving} className="w-full rounded-xl bg-[#B9E769] px-6 py-3.5 font-heading text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto">
            {saving ? 'Saving changes…' : 'Save changes'}
          </button>
        </div>
      </form>
    </section>
  )
}
