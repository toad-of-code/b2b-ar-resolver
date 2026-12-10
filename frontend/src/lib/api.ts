const LOCAL_DEV_API_BASE = "http://localhost:8000"
const DEMO_SESSION_STORAGE_KEY = "b2b_ar_demo_session"

/**
 * Resolves the backend API base URL from NEXT_PUBLIC_API_BASE_URL.
 * Falls back to localhost only in non-production environments; fails fast in production.
 */
export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim()
  if (configured) {
    return configured.replace(/\/+$/, "")
  }

  if (process.env.NODE_ENV === "production") {
    throw new Error(
      "Missing NEXT_PUBLIC_API_BASE_URL in production environment."
    )
  }

  return LOCAL_DEV_API_BASE
}

/**
 * Returns a persistent per-browser demo session token so public visitors
 * only view their own synthetic invoices.
 */
export function getDemoSessionId(): string | null {
  if (typeof window === "undefined") {
    return null
  }
  try {
    let sessionId = window.sessionStorage.getItem(DEMO_SESSION_STORAGE_KEY)
    if (!sessionId) {
      sessionId =
        typeof window.crypto?.randomUUID === "function"
          ? window.crypto.randomUUID()
          : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
      window.sessionStorage.setItem(DEMO_SESSION_STORAGE_KEY, sessionId)
    }
    return sessionId
  } catch {
    return null
  }
}

export async function apiFetch(
  path: string,
  init?: RequestInit
): Promise<Response> {
  const baseUrl = getApiBaseUrl()
  const normalizedPath = path.startsWith("/") ? path : `/${path}`
  const headers = new Headers(init?.headers)
  const sessionId = getDemoSessionId()
  if (sessionId && !headers.has("X-Demo-Session")) {
    headers.set("X-Demo-Session", sessionId)
  }
  return fetch(`${baseUrl}${normalizedPath}`, {
    ...init,
    headers,
  })
}
