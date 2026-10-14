import axios from 'axios'

// Local: '' -> gọi /api/v1 qua Vite proxy. Production: URL backend từ VITE_API_BASE_URL.
export const API_BASE_URL = `${(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')}/api/v1`

export const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 20_000 })
