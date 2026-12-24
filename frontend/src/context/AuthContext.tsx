import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import {
  getCurrentUser,
  loginUser,
  registerUser,
} from '../services/api'
import type { RegistrationData, UserProfile } from '../services/api'

const AUTH_TOKEN_STORAGE_KEY = 'twiggy_genie_auth_token'

export interface AuthContextValue {
  user: UserProfile | null
  token: string | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (data: RegistrationData) => Promise<void>
  logout: () => void
}

interface AuthProviderProps {
  children: ReactNode
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function restoreSession() {
      const storedToken = sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)

      if (!storedToken) {
        setLoading(false)
        return
      }

      try {
        const currentUser = await getCurrentUser(storedToken)
        setToken(storedToken)
        setUser(currentUser)
      } catch {
        sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY)
      } finally {
        setLoading(false)
      }
    }

    void restoreSession()
  }, [])

  async function login(email: string, password: string) {
    const response = await loginUser({ email, password })
    sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, response.access_token)
    setToken(response.access_token)
    setUser(response.user)
  }

  async function register(data: RegistrationData) {
    const response = await registerUser(data)
    sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, response.access_token)
    setToken(response.access_token)
    setUser(response.user)
  }

  function logout() {
    sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY)
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
