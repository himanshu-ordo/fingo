import { useEffect } from 'react'
import { create } from 'zustand'
import { request, setSignedOutHandler } from '../../lib/api'

export interface User {
  id: string
  email: string
}

export interface Credentials {
  email: string
  password: string
}

interface Session {
  /** `loading` until the API has said who is signed in. */
  status: 'loading' | 'signed-in' | 'signed-out' | 'unavailable'
  user: User | null
  load: () => Promise<void>
  register: (credentials: Credentials) => Promise<void>
  logIn: (credentials: Credentials) => Promise<void>
  logOut: () => Promise<void>
}

type Reply = { user: User | null }

const stateFor = ({ user }: Reply) =>
  ({ user, status: user ? 'signed-in' : 'signed-out' }) as const

export const useSession = create<Session>()((set) => {
  const post = (action: string, data?: Credentials) =>
    request<Reply>({ method: 'POST', url: `/auth/${action}`, data })

  setSignedOutHandler(() => set(stateFor({ user: null })))

  return {
    status: 'loading',
    user: null,
    load: async () => {
      set({ status: 'loading' })
      try {
        set(stateFor(await request<Reply>({ url: '/auth/session' })))
      } catch {
        set({ status: 'unavailable', user: null })
      }
    },
    register: async (credentials) => set(stateFor(await post('register', credentials))),
    logIn: async (credentials) => set(stateFor(await post('login', credentials))),
    logOut: async () => set(stateFor(await post('logout'))),
  }
})

/** Finds out who is signed in, once per visit. */
export function useKnownSession() {
  const session = useSession()
  const { load } = session
  useEffect(() => {
    if (useSession.getState().status === 'loading') void load()
  }, [load])
  return session
}
