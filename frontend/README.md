# ilina-home

框架首页的前端：React + MUI + TanStack Query + Vite。

## 它做什么

`GET /` 由 `server.py` 直出 `assets/home/index.html`；页面加载后调 `GET /plugins`
拉取插件卡片清单并渲染。

**卡片不是写死在这里的。** 哪个插件在自己的 `Index` 类上声明了 `entries`，
首页就多一张卡；没声明的就不出现。加插件不需要改这个工程、不需要重新构建。

## 开发

```bash
npm install        # 或 pnpm install
npm run dev        # http://localhost:5173
```

`vite.config.ts` 里已经把 `/plugins`、`/events`、`/ciallo` 代理到 `127.0.0.1:23535`，
所以后端要先跑起来（工程根 `python main.py`）。新插件的页面想在 dev 里点开，
就在 `proxy` 里补一条它的路径前缀。

## 构建

```bash
npm run build
```

产物直接落到 `../assets/home/`（`outDir`），`base` 是 `/assets/home/`。

**产物要一起提交**——部署侧只拉代码、不跑构建。忘了提交就是线上白屏。

改了 `outDir` 或 `base`，记得同步改 `server.py` 里的 `HOME_INDEX` 和 `app.mount('/assets', ...)`。
