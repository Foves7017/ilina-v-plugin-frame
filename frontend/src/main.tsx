// main.tsx
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import { ThemeProvider } from '@mui/material/styles'
import CssBaseline from '@mui/material/CssBaseline'
import theme from './theme'

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
// 首页自带字体（Maple Mono NF CN，@font-face 见 fonts.css）
import './fonts.css'

// 1. 创建 QueryClient（放在组件外面，避免每次渲染都重建）
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000,        // 5 分钟内数据算“新鲜”，不会重复请求
      gcTime: 10 * 60 * 1000,          // 10 分钟后未被使用的缓存被回收（v5 中 cacheTime 改名 gcTime）
      retry: 1,                        // 失败只重试 1 次（默认 3 次）
      refetchOnWindowFocus: false,     // 窗口重新聚焦时不自动刷新（按需开启）
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider theme={theme} noSsr>
        <CssBaseline />
        <App />
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
)
