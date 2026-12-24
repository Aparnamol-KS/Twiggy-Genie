
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

function Login() {
    const [showPassword, setShowPassword] = useState(false)
    const [email, setEmail] = useState('')
    const [password, setPassword] = useState('')
    const [submitting, setSubmitting] = useState(false)
    const [error, setError] = useState('')
    const { login } = useAuth()
    const navigate = useNavigate()

    async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
        e.preventDefault()
        setError('')
        setSubmitting(true)

        try {
            await login(email, password)
            navigate('/chat')
        } catch (loginError) {
            setError(loginError instanceof Error ? loginError.message : 'Unable to sign in. Please try again.')
        } finally {
            setSubmitting(false)
        }
    }

    return (
        <main className="min-h-dvh overflow-x-hidden overflow-y-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden bg-[#111713] px-5 py-5 text-[#F5F3E9] md:px-10">

            {/* Brand */}
            <header className="mx-auto flex max-w-7xl items-center justify-between">
                <Link to="/" className="font-heading text-2xl font-extrabold tracking-tight">
                    twiggy<span className="text-[#B9E769]">.</span>
                </Link>

                <p className="hidden text-sm text-[#89958A] sm:block">
                    Your personal food companion
                </p>
            </header>

            {/* Main content */}
            <section className="mx-auto grid min-h-[calc(100dvh-120px)] max-w-7xl items-center gap-10 py-8 lg:grid-cols-2 lg:gap-16 lg:py-6">

                {/* Welcome section */}
                <div className="flex flex-col justify-center">

                    <span className="mb-4 w-fit rounded-full border border-[#B9E769]/30 bg-[#B9E769]/10 px-4 py-2 text-xs font-semibold tracking-widest text-[#B9E769]">
                        YOUR FOOD. YOUR WAY.
                    </span>

                    <h1 className="max-w-xl font-heading text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
                        Good food,
                        <br />
                        great moods,
                        <br />
                        <span className="text-[#B9E769]">zero hassle.</span>
                    </h1>

                    <p className="mt-4 max-w-md text-base leading-8 text-[#A6B0A5]">
                        Meet your personal food genie. Discover restaurants,
                        find dishes you love, and order with just a conversation.
                    </p>

                    {/* Feature highlights */}
                    <div className="mt-7 grid max-w-md grid-cols-2 gap-4">

                        <div className="rounded-2xl border border-white/10 bg-[#202A22] p-4">
                            <span className="text-2xl">🥗</span>
                            <h3 className="mt-3 font-heading font-semibold">
                                Made for you
                            </h3>
                            <p className="mt-1 text-xs leading-5 text-[#89958A]">
                                Your food preferences, always considered.
                            </p>
                        </div>

                        <div className="rounded-2xl border border-white/10 bg-[#202A22] p-4">
                            <span className="text-2xl">✨</span>
                            <h3 className="mt-3 font-heading font-semibold">
                                Powered by Genie
                            </h3>
                            <p className="mt-1 text-xs leading-5 text-[#89958A]">
                                Just chat. Let Genie handle the rest.
                            </p>
                        </div>

                    </div>
                </div>

                {/* Login card */}
                <div className="mx-auto w-full max-w-xl lg:justify-self-end">

                    <div className="rounded-3xl border border-white/10 bg-[#19221B] p-6 shadow-2xl shadow-black/20 sm:p-8">

                        <div className="mb-8">
                            <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#B9E769]/15 text-2xl">
                                ✦
                            </div>

                            <h2 className="font-heading text-3xl font-bold">
                                Welcome back!
                            </h2>

                            <p className="mt-2 text-sm text-[#89958A]">
                                {submitting ? 'Signing in...' : 'Sign in'}
                            </p>
                        </div>

                        <form onSubmit={handleSubmit} className="space-y-5">

                            {/* Email */}
                            <div>
                                <label htmlFor="email" className="mb-2 block text-sm font-medium">
                                    Email address
                                </label>

                                <input
                                    id="email"
                                    type="email"
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                    placeholder="you@example.com"
                                    autoComplete="email"
                                    required
                                    className="w-full rounded-xl border border-white/10 bg-[#111713] px-4 py-3 text-sm outline-none transition placeholder:text-[#667267] focus:border-[#B9E769]"
                                />
                            </div>

                            {/* Password */}
                            <div>
                                <div className="mb-2 flex items-center justify-between">
                                    <label htmlFor="password" className="text-sm font-medium">
                                        Password
                                    </label>

                                    <button
                                        type="button"
                                        className="text-xs text-[#B9E769] hover:underline"
                                    >
                                        Forgot password?
                                    </button>
                                </div>

                                <div className="relative">
                                    <input
                                        id="password"
                                        type={showPassword ? 'text' : 'password'}
                                        value={password}
                                        onChange={(e) => setPassword(e.target.value)}
                                        placeholder="Enter your password"
                                        autoComplete="current-password"
                                        required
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

                            {/* Remember me */}
                            <label className="flex cursor-pointer items-center gap-2 text-sm text-[#A6B0A5]">
                                <input
                                    type="checkbox"
                                    className="accent-[#B9E769]"
                                />
                                Remember me
                            </label>

                            {error && (
                                <p role="alert" className="rounded-xl border border-red-400/30 bg-red-400/10 px-4 py-3 text-sm text-red-200">
                                    {error}
                                </p>
                            )}

                            {/* Submit */}
                            <button
                                type="submit"
                                disabled={submitting}
                                className="w-full rounded-xl bg-[#B9E769] py-3.5 font-heading text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] hover:shadow-lg hover:shadow-[#B9E769]/10 active:scale-[0.98]"
                            >
                                {submitting ? 'Signing in...' : 'Sign in'}
                            </button>

                        </form>

                        {/* Register navigation */}
                        <div className="my-7 flex items-center gap-4">
                            <div className="h-px flex-1 bg-white/10" />
                            <span className="text-xs text-[#89958A]">OR</span>
                            <div className="h-px flex-1 bg-white/10" />
                        </div>

                        <p className="text-center text-sm text-[#A6B0A5]">
                            Don't have an account?

                            <Link
                                to="/register"
                                className="ml-1 font-semibold text-[#B9E769] hover:underline"
                            >
                                Sign up
                            </Link>
                        </p>

                    </div>

                    <p className="mt-6 text-center text-xs text-[#667267]">
                        By continuing, you agree to Twiggy Genie's Terms and Privacy Policy.
                    </p>

                </div>
            </section>
        </main>
    )
}

export default Login
