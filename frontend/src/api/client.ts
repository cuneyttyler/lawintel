import axios from 'axios'

const ACCESS_KEY = 'lawintel_access'
const REFRESH_KEY = 'lawintel_refresh'
export const baseURL = import.meta.env.VITE_API_BASE_URL

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY)
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY)
}

export function setTokens(access: string, refresh?: string) {
  localStorage.setItem(ACCESS_KEY, access)
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

// localtunnel shows an HTML "do you trust this link" interstitial (HTTP 511)
// to any request with a real browser User-Agent, on first visit per public
// IP — fine for a top-level page load (the user can click through), but our
// own background API calls can't click through an HTML page. This header is
// localtunnel's own documented bypass for exactly that case; harmless
// no-op against any other host (Django/production ignore unknown headers).
const TUNNEL_BYPASS_HEADERS = { 'bypass-tunnel-reminder': 'true' }

const client = axios.create({ baseURL, headers: TUNNEL_BYPASS_HEADERS })

client.interceptors.request.use((config) => {
  const token = getAccessToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshPromise: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const refresh = getRefreshToken()
  if (!refresh) return null
  try {
    const res = await axios.post(`${baseURL}/auth/refresh/`, { refresh }, { headers: TUNNEL_BYPASS_HEADERS })
    setTokens(res.data.access, res.data.refresh)
    return res.data.access as string
  } catch {
    clearTokens()
    return null
  }
}

client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config
    const url: string = original?.url ?? ''
    const isAuthEndpoint = url.includes('/auth/login') || url.includes('/auth/refresh') || url.includes('/auth/register')

    if (error.response?.status === 401 && original && !original._retry && !isAuthEndpoint) {
      original._retry = true
      if (!refreshPromise) refreshPromise = refreshAccessToken()
      const newToken = await refreshPromise
      refreshPromise = null
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`
        return client(original)
      }
    }
    return Promise.reject(error)
  },
)

export default client
