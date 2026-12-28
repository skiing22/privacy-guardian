import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import {
  fetchDemo,
  fetchSession,
  login,
  logout,
  SESSION_KEY,
  startDemo,
  type Session,
} from '../../api/auth'

export function useSession() {
  return useQuery({ queryKey: SESSION_KEY, queryFn: fetchSession, staleTime: 60_000 })
}

/** A new session began: forget the last user's data, then load who we are now. */
async function sessionStarted(qc: QueryClient) {
  qc.removeQueries({ predicate: (q) => q.queryKey[0] !== SESSION_KEY[0] })
  qc.setQueryData<Session>(SESSION_KEY, await fetchSession())
}

export function useDemo() {
  return useQuery({ queryKey: ['demo'], queryFn: fetchDemo, staleTime: Infinity })
}

export function useStartDemo() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: startDemo, onSuccess: () => sessionStarted(qc) })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { email: string; password: string }) => login(v.email, v.password),
    onSuccess: () => sessionStarted(qc),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: logout,
    // Even if the request fails, forget everything locally: the user asked to leave.
    onSettled: () => {
      qc.clear()
      qc.setQueryData<Session>(SESSION_KEY, { user: null, ended: false })
    },
  })
}
