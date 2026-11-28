import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // 产物落到框架的全局公共资源目录 assets/home/，由 server.py 挂到 /assets/*
    // outDir 在 root 之外，必须显式 emptyOutDir，否则 vite 不清理、旧 hash 文件会越积越多
    outDir: '../assets/home',
    emptyOutDir: true,
  },
  // 必须与挂载点一致：assets/home/ → /assets/home/*
  base: '/assets/home/',
  server: {
    // dev(5173) 时页面与接口不同源，靠这里转发到后端；
    // 正式环境首页本身就由后端直出，不经过 proxy。
    // 首页只拉 /plugins；其余几条是为了在 dev 里也能点开卡片。
    // 加新插件后如果它的页面也想在 dev 里点开，在这里补一条前缀。
    proxy: {
      '/plugins': { target: 'http://127.0.0.1:23535', changeOrigin: true },
      '/events': { target: 'http://127.0.0.1:23535', changeOrigin: true },
      '/ciallo': { target: 'http://127.0.0.1:23535', changeOrigin: true },
    },
  },
})
