import axios from 'axios'

const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL ||
  `${window.location.origin}${import.meta.env.BASE_URL.replace(/\/$/, '')}`

export const api = axios.create({
  baseURL: apiBaseUrl,
  withCredentials: true,
})

export interface SellingPoint {
  id: string
  name: string
  default_selected: boolean
}

export interface StorePayload {
  id: string
  name: string
  status: string
  sellingPoints: SellingPoint[]
  defaultSellingPointIds: string[]
}

export interface QrPayload {
  id: string
  storeName: string
  sellingPointIds: string[]
  sellingPointNames: string[]
  createdAt: string
  customerUrl: string
  qrCodeDataUrl: string
  frontdeskScript: string
}

export interface ReviewCandidate {
  id: string
  body: string
  tone: string
  sellingPointNames: string[]
  fallback: boolean
}

export interface VisitPayload {
  id: string
  qrId: string
  storeName: string
  sellingPointNames: string[]
  candidates: ReviewCandidate[]
  copiedReviewId: string | null
  copiedAt: string | null
}

export interface StatsPayload {
  qrcodeCount: number
  scanCount: number
  copyCount: number
  copyRate: number
  fallbackCopyCount: number
  storeReviewCount: number
  fallbackReviewCount: number
}

interface ApiResponse<T> {
  success: boolean
  data: T
}

export async function login(phone: string, password: string): Promise<void> {
  await api.post('/api/auth/login', { phone, password })
}

export async function hasSession(): Promise<boolean> {
  try {
    const response = await api.get<ApiResponse<{ authenticated: boolean }>>('/api/auth/session')
    return response.data.data.authenticated
  } catch {
    return false
  }
}

export async function getCurrentStore(): Promise<StorePayload> {
  const response = await api.get<ApiResponse<StorePayload>>('/api/store/current')
  return response.data.data
}

export async function createQrCode(sellingPointIds: string[]): Promise<QrPayload> {
  const frontendBaseUrl = `${window.location.origin}${import.meta.env.BASE_URL}`.replace(/\/$/, '')
  const response = await api.post<ApiResponse<QrPayload>>('/api/qrcodes', {
    sellingPointIds,
    frontendBaseUrl,
  })
  return response.data.data
}

export async function getQrCode(qrId: string): Promise<QrPayload> {
  const frontendBaseUrl = `${window.location.origin}${import.meta.env.BASE_URL}`.replace(/\/$/, '')
  const response = await api.get<ApiResponse<QrPayload>>(`/api/qrcodes/${qrId}`, {
    params: { frontend_base_url: frontendBaseUrl },
  })
  return response.data.data
}

export async function createVisit(qrId: string): Promise<VisitPayload> {
  const response = await api.post<ApiResponse<VisitPayload>>(`/api/qrcodes/${qrId}/visits`)
  return response.data.data
}

export async function getVisit(visitId: string): Promise<VisitPayload> {
  const response = await api.get<ApiResponse<VisitPayload>>(`/api/visits/${visitId}`)
  return response.data.data
}

export async function copyReview(visitId: string, reviewId: string): Promise<VisitPayload> {
  const response = await api.post<ApiResponse<VisitPayload>>(`/api/visits/${visitId}/copy`, {
    reviewId,
  })
  return response.data.data
}

export async function getStats(): Promise<StatsPayload> {
  const response = await api.get<ApiResponse<StatsPayload>>('/api/stats/summary')
  return response.data.data
}
