import axios from 'axios'

/** Turns an Axios/network error into a short Portuguese sentence naming the problem. */
export function describeError(e: unknown, what = 'os dados'): string {
  if (axios.isAxiosError(e)) {
    if (e.code === 'ECONNABORTED') return `O servidor demorou demais para responder ao carregar ${what}.`
    if (!e.response) return `Sem conexão com o servidor ao carregar ${what}. Verifique a rede ou a VPN.`
    const status = e.response.status
    const detail = (e.response.data as { detail?: unknown } | undefined)?.detail
    if (status >= 500) return `O servidor encontrou um erro ao carregar ${what} (HTTP ${status}).`
    if (status === 403) return `Seu usuário não tem permissão para ver ${what}.`
    if (typeof detail === 'string' && detail) return `Não foi possível carregar ${what}: ${detail}.`
    return `Não foi possível carregar ${what} (HTTP ${status}).`
  }
  return `Erro inesperado ao carregar ${what}.`
}

/** Error text from an API response for save/delete actions (falls back to a generic message). */
export function apiDetail(e: unknown, fallback: string): string {
  if (axios.isAxiosError(e)) {
    const detail = (e.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string' && detail) return detail
    if (!e.response) return 'Sem conexão com o servidor.'
  }
  return fallback
}
