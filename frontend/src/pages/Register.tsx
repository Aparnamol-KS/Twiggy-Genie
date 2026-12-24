
import { useState } from 'react'
import { Link } from 'react-router-dom'

function Register() {
    const [showPassword, setShowPassword] = useState(false)

    return (
        <main className="min-h-dvh overflow-x-hidden bg-[#111713] px-5 py-6 text-[#F5F3E9] md:px-10">

            {/* Brand */}
            <header className="mx-auto flex max-w-7xl items-center justify-between">
                <a href="/" className="font-heading text-2xl font-extrabold">
                    twiggy<span className="text-[#B9E769]">.</span>
                </a>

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

                        <form
                            onSubmit={(e) => {
                                e.preventDefault()
                                alert('Registration UI is ready. Backend integration comes next.')
                            }}
                            className="space-y-4"
                        >

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Full name
                                </label>
                                <input
                                    type="text"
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
                                    defaultValue=""
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm text-[#A6B0A5] outline-none focus:border-[#B9E769]"
                                >
                                    <option value="" disabled>Select your city</option>
                                    <option>Bengaluru</option>
                                    <option>Chennai</option>
                                    <option>Delhi</option>
                                    <option>Hyderabad</option>
                                    <option>Mumbai</option>
                                    <option>Pune</option>
                                </select>
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium">
                                    Food preference
                                </label>
                                <select
                                    required
                                    defaultValue=""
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
                                <label className="mb-2 block text-sm font-medium">
                                    Default food budget (₹)
                                </label>
                                <input
                                    type="number"
                                    min="1"
                                    placeholder="e.g. 500"
                                    required
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]"
                                />
                            </div>

                            <button
                                type="submit"
                                className="w-full rounded-xl bg-[#B9E769] py-3.5 font-heading text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] active:scale-[0.98]"
                            >
                                Create account <span className="ml-2">→</span>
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
