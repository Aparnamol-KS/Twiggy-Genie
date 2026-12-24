
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import type { Diet, RegistrationData } from '../services/api'

function Register() {
    const [showPassword, setShowPassword] = useState(false)
    const [name, setName] = useState('')
    const [email, setEmail] = useState('')
    const [password, setPassword] = useState('')
    const [city, setCity] = useState('')
    const [address, setAddress] = useState('')
    const [diet, setDiet] = useState<Diet | ''>('')
    const [allergens, setAllergens] = useState<string[]>([])
    const [budget, setBudget] = useState('')
    const [submitting, setSubmitting] = useState(false)
    const [error, setError] = useState('')
    const { register } = useAuth()
    const navigate = useNavigate()

    async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
        e.preventDefault()
        setError('')
        setSubmitting(true)
        const data: RegistrationData = { name, email, password, city, address, diet: diet as Diet, allergens, budget: budget === '' ? null : Number(budget) }
        try {
            await register(data)
            navigate('/chat')
        } catch (registrationError) {
            setError(registrationError instanceof Error ? registrationError.message : 'Unable to create your account. Please try again.')
        } finally {
            setSubmitting(false)
        }
    }

    return (
        <main className="min-h-dvh overflow-x-hidden bg-[#111713] px-5 py-6 text-[#F5F3E9] md:px-10">

            {/* Brand */}
            <header className="mx-auto flex max-w-7xl items-center justify-between">
                <Link to="/" className="font-heading text-2xl font-extrabold">
                    twiggy<span className="text-[#B9E769]">.</span>
                </Link>

                <p className="hidden text-sm text-[#89958A] sm:block">
                    Your personal food companion
                </p>
            </header>
            <section className="mx-auto grid min-h-[calc(100dvh-100px)] max-w-7xl grid-cols-1 items-start gap-10 py-8 lg:grid-cols-2 lg:gap-16">
                {/* Welcome panel */}
                <div className="pt-2 lg:pt-6">
                    <span className="inline-block rounded-full border border-[#B9E769]/30 bg-[#B9E769]/10 px-4 py-2 text-xs font-semibold tracking-widest text-[#B9E769]">
                        LET'S GET STARTED
                    </span>

                    <h1 className="mt-6 max-w-xl font-heading text-4xl font-extrabold leading-tight sm:text-5xl lg:text-6xl">
                        Your cravings,
                        <br />
                        your choices,
                        <br />
                        <span className="text-[#B9E769]">your Genie.</span>
                    </h1>

                    <p className="mt-5 max-w-md leading-8 text-[#A6B0A5]">
                        Create your account and let Genie discover food
                        that matches your taste, preferences and budget.
                    </p>

                    <div className="mt-8 flex flex-wrap gap-3">
                        {['🥗 Your diet', '❤️ Your favourites', '✨ Your preferences'].map((item) => (
                            <span
                                key={item}
                                className="rounded-full border border-white/10 bg-[#202A22] px-4 py-2 text-sm text-[#A6B0A5]"
                            >
                                {item}
                            </span>
                        ))}
                    </div>
                </div>

                {/* Registration form */}
                <div className="mx-auto w-full max-w-xl lg:justify-self-end">

                    <div className="rounded-3xl border border-white/10 bg-[#19221B] p-7 shadow-2xl shadow-black/20 sm:p-9">

                        <div className="mb-7">
                            <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#B9E769]/15 text-2xl">
                                ✦
                            </div>

                            <h2 className="font-heading text-3xl font-bold">
                                Create account
                            </h2>

                            <p className="mt-2 text-sm text-[#89958A]">
                                A few details and you're ready to go!
                            </p>
                        </div>

                        <form onSubmit={handleSubmit} className="space-y-4">

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Full name
                                </label>
                                <input
                                    type="text"
                                    value={name}
                                    onChange={(e) => setName(e.target.value)}
                                    placeholder="Enter your full name"
                                    required
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]"
                                />
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Email address
                                </label>
                                <input
                                    type="email"
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                    placeholder="you@example.com"
                                    required
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]"
                                />
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Password
                                </label>

                                <div className="relative">
                                    <input
                                        type={showPassword ? 'text' : 'password'}
                                        value={password}
                                        onChange={(e) => setPassword(e.target.value)}
                                        placeholder="Create a password"
                                        required
                                        minLength={8}
                                        className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 pr-20 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]"
                                    />

                                    <button
                                        type="button"
                                        onClick={() => setShowPassword(!showPassword)}
                                        className="absolute right-4 top-1/2 -translate-y-1/2 text-xs text-[#89958A] hover:text-[#B9E769]"
                                    >
                                        {showPassword ? 'Hide' : 'Show'}
                                    </button>
                                </div>
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Your city
                                </label>
                                <select
                                    required
                                    value={city}
                                    onChange={(e) => setCity(e.target.value)}
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#A6B0A5] outline-none focus:border-[#B9E769]"
                                >
                                    <option value="" disabled>Select your city</option>
                                    <option value="Bengaluru">Bengaluru</option>
                                    <option value="Chennai">Chennai</option>
                                    <option value="Delhi">Delhi</option>
                                    <option value="Hyderabad">Hyderabad</option>
                                    <option value="Mumbai">Mumbai</option>
                                    <option value="Pune">Pune</option>
                                </select>
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Food preference
                                </label>
                                <select
                                    required
                                    value={diet}
                                    onChange={(e) => setDiet(e.target.value as Diet | '')}
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#A6B0A5] outline-none focus:border-[#B9E769]"
                                >
                                    <option value="" disabled>Select your preference</option>
                                    <option value="veg">Vegetarian</option>
                                    <option value="eggetarian">Eggetarian</option>
                                    <option value="nonveg">Non-vegetarian</option>
                                    <option value="jain">Jain</option>
                                </select>
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium">Delivery address</label>
                                <textarea value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Enter your delivery address" required maxLength={500} rows={3} className="w-full resize-y rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]" />
                            </div>

                            <fieldset>
                                <legend className="mb-2 block text-sm font-medium">Allergens (optional)</legend>
                                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                                    {[
                                        ['dairy', 'Dairy'], ['gluten', 'Gluten'], ['soy', 'Soy'],
                                        ['peanut', 'Peanut'], ['tree_nut', 'Tree nuts'], ['egg', 'Egg'], ['shellfish', 'Shellfish'],
                                    ].map(([value, label]) => (
                                        <label key={value} className="flex items-center gap-2 text-sm text-[#A6B0A5]">
                                            <input type="checkbox" value={value} checked={allergens.includes(value)} onChange={(e) => setAllergens((current) => e.target.checked ? [...current, value] : current.filter((item) => item !== value))} className="accent-[#B9E769]" />
                                            {label}
                                        </label>
                                    ))}
                                </div>
                            </fieldset>

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Default food budget (₹)
                                </label>
                                <input
                                    type="number"
                                    min="1"
                                    placeholder="e.g. 500"
                                    value={budget}
                                    onChange={(e) => setBudget(e.target.value)}
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]"
                                />
                            </div>

                            {error && <p role="alert" className="rounded-xl border border-red-400/30 bg-red-400/10 px-4 py-3 text-sm text-red-200">{error}</p>}

                            <button
                                type="submit"
                                disabled={submitting}
                                className="w-full rounded-xl bg-[#B9E769] py-3.5 font-heading text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-60"
                            >
                                {submitting ? 'Creating account...' : <>Create account <span className="ml-2">→</span></>}
                            </button>

                        </form>

                        <div className="mt-6 text-center text-sm text-[#A6B0A5]">
                            Already have an account?
                            <Link
                                to="/"
                                className="ml-1 font-semibold text-[#B9E769] hover:underline"
                            >
                                Sign in
                            </Link>
                        </div>

                    </div>
                </div>
            </section>
        </main>
    )
}

export default Register
