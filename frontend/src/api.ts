import axios from 'axios'
import { useAuthStore } from './stores/auth'

const http = axios.create({ baseURL: '/api', withCredentials: true })

http.interceptors.request.use((config) => {
  const auth = useAuthStore()
  if (auth.accessToken) {
    config.headers.Authorization = `Bearer ${auth.accessToken}`
  }
  return config
})

let refreshing: Promise<void> | null = null

http.interceptors.response.use(
  (r) => r,
  async (err) => {
    const orig = err.config
    if (err.response?.status === 401 && !orig._retry) {
      orig._retry = true
      if (!refreshing) {
        const auth = useAuthStore()
        refreshing = auth.refresh().finally(() => { refreshing = null })
      }
      try {
        await refreshing
        const auth = useAuthStore()
        orig.headers.Authorization = `Bearer ${auth.accessToken}`
        return http(orig)
      } catch {
        const auth = useAuthStore()
        auth.clear()
        window.location.href = '/login'
      }
    }
    return Promise.reject(err)
  }
)

export default http

export interface User {
  id: number
  name: string
  username: string
  email: string
  role: string
  is_active: boolean
}

export interface MonitoredLink {
  id: number
  router_id: number
  router_ip_snapshot: string
  router_name_snapshot: string
  protocol: string
  ifindex: number
  vlan: number | null
  tag: string
  description: string
  color_hex: string
  sampling_rate_in: number
  sampling_rate_out: number
  peer_asn: number | null
  enabled: boolean
  valid_to: string | null
}

export interface CollectorListener {
  id: number
  collector_listener_id: number
  name: string
  protocol: string
  bind_host: string
  port: number
  enabled: boolean
  valid_to: string | null
}

export interface TrafficLinkOption {
  id: number
  tag: string
  description: string
  color_hex: string
  router_name: string
  router_ip: string
  protocol: string
  ifindex: number
  vlan: number | null
}

export interface TopASLinkBucket {
  bucket_start: string
  bytes_v4_in: number
  bytes_v4_out: number
  bytes_v6_in: number
  bytes_v6_out: number
}

export interface TopASLinkSeries {
  monitored_link_id: number
  tag: string
  color_hex: string
  buckets: TopASLinkBucket[]
}

export interface TopASItem {
  asn: number
  as_name: string | null
  country_code: string | null
  total_bytes: number
  bytes_v4_in: number
  bytes_v4_out: number
  bytes_v6_in: number
  bytes_v6_out: number
  link_series: TopASLinkSeries[]
}

export interface TopASResponse {
  from_ts: string
  to_ts: string
  limit: number
  link_ids: number[]
  items: TopASItem[]
  bucket_seconds: number
}

export interface LinkUsageSeriesPoint {
  bucket_start: string
  total_bytes: number
  bytes_v4_in: number
  bytes_v4_out: number
  bytes_v6_in: number
  bytes_v6_out: number
}

export interface LinkUsageASItem {
  asn: number
  as_name: string | null
  total_bytes: number
  series: LinkUsageSeriesPoint[]
}

export interface LinkUsageLinkItem {
  monitored_link_id: number
  tag: string
  description: string
  color_hex: string
  items: LinkUsageASItem[]
}

export interface LinkUsageResponse {
  from_ts: string
  to_ts: string
  limit: number
  link_ids: number[]
  links: LinkUsageLinkItem[]
  bucket_seconds: number
}

export interface ASHistoryPoint {
  bucket_start: string
  bytes_v4_in: number
  bytes_v4_out: number
  bytes_v6_in: number
  bytes_v6_out: number
  packets_v4_in: number
  packets_v4_out: number
  packets_v6_in: number
  packets_v6_out: number
  flows_v4_in: number
  flows_v4_out: number
  flows_v6_in: number
  flows_v6_out: number
}

export interface ASHistoryLinkSeries {
  monitored_link_id: number
  tag: string
  color_hex: string
  buckets: TopASLinkBucket[]
}

export interface ASHistoryResponse {
  asn: number
  as_name: string | null
  country_code: string | null
  from_ts: string
  to_ts: string
  link_ids: number[]
  points: ASHistoryPoint[]
  link_series: ASHistoryLinkSeries[]
  bucket_seconds: number
}

export interface Settings {
  history_retention_days: number
  collector_config_generation: number
}
