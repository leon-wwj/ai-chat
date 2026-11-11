import axios from 'axios'
import type { AxiosError, AxiosInstance } from 'axios'

// 用空字符串 + 相对路径：开发时由 Vite 的 proxy 转发到 localhost:8000，
// 部署后由 Nginx 反代到后端容器。这样同一份构建产物在哪都能用。
// 注意不能写 '/'：axios 会把 '/' + '/chat' 拼成 '//chat'（协议相对 URL）。
const BASE_URL = ''
const TIMEOUT_MS = 10000

export interface ApiErrorBody {
  error?: string
}

const request: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: TIMEOUT_MS
})

request.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const detail = error.response?.data?.error || error.message
    return Promise.reject(new Error(detail))
  }
)

export default request
