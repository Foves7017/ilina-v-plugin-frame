from contextvars import ContextVar

from fastapi.responses import JSONResponse

# ─────────────────────────── 请求身份 ───────────────────────────

REQUEST_USER: ContextVar[str | None] = ContextVar('ilina_request_user', default=None)
""" 当前请求的用户名（Nginx 注入的 `X-Ilina-Username`）

由 `server.py` 的 `RequestUserMiddleware` 在每个 HTTP 请求进来时写入，
请求结束时复位。MCP 工具（同步函数跑在 anyio 线程池里）同样读得到——
实测 200 并发各自拿到自己的值，不串味。

⚠️ 全进程只能有这一份。要是某个插件自己再 `ContextVar('ilina_request_user')`
   建一个同名的，写和读就不是同一个对象，下游永远读到 None（而且不报错）。
"""

# ─────────────────────────── 请求设备 ───────────────────────────

REQUEST_DEVICE: ContextVar[str | None] = ContextVar('ilina_request_device', default=None)
"""当前请求的设备名（Nginx 注入的 `X-Ilina-DeviceName`）

由 `server.py` 的 `RequestUserMiddleware` 与 `REQUEST_USER` **一起写入、一起复位**。

值来自鉴权服务（`verify_nginx.py`）注入的第二个头：
- 走 API-Key：真实设备名
- 走 Cookie 会话：占位符 `browser`（常量 `BROWSER_DEVICE_NAME`）——
  它**不是**设备名，别拿它去查设备表

⚠️ 它只是元信息，不是数据归属。取不到时**不要**像 `MissingIdentity` 那样拒服务，
   由用它的人回退到一个默认值即可（例如 `DEVICE_NAME`）。

典型用法（写进数据的「是谁产生的」字段，而不是决定数据存哪里）：

    device = REQUEST_DEVICE.get() or DEVICE_NAME

⚠️ 与 `REQUEST_USER` 同理：全进程只能有这一份，插件别自己再建一个同名的。
"""


# ─────────────────────────── ASGI 中间件 ───────────────────────────

class RequestUserMiddleware:
    """把 Nginx 注入的 `X-Ilina-Username` / `X-Ilina-DeviceName`
    分别放进 `REQUEST_USER` / `REQUEST_DEVICE`

    插件靠这个上下文知道「这次请求是谁」，以便按用户分文件存数据。
    MCP 工具也能读到——`get_http_headers()` 那条路只在 MCP 请求里有值，
    HTTP 路由下返回空字典，所以两边共用这一份 ContextVar 才统一。

    写成纯 ASGI 而不是 `BaseHTTPMiddleware`：不缓冲响应体，MCP 的 SSE 长连接安全，
    而且能覆盖 `mount` 进来的子应用（`/mcp` 就是 mount 的）。

    ⚠️ 它只写 ContextVar，**不拦人**。请求没有这个头也照常往下走，
       身份是 None。要不要拒绝由路由函数自己决定（见 `guard_identity`）。

    `X-Ilina-DeviceName` 同理：没有就是 None。但它是**元信息**不是归属依据，
    取不到**不该**拒请求，用它的插件自己回退（`REQUEST_DEVICE.get() or DEVICE_NAME`）。
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        raw = dict(scope.get('headers') or [])
        user = raw.get(b'x-ilina-username')
        device = raw.get(b'x-ilina-devicename')
        user_token = REQUEST_USER.set(user.decode('latin-1') if user else None)
        device_token = REQUEST_DEVICE.set(device.decode('latin-1') if device else None)
        try:
            await self.app(scope, receive, send)
        finally:
            REQUEST_USER.reset(user_token)
            REQUEST_DEVICE.reset(device_token)


def guard_identity(require_identity: bool) -> None:
    """内建路由的身份检查

    中间件只写 ContextVar、不挡人，所以「要不要身份」必须由路由自己判断。
    插件各自怎么判是插件的事，这里只管框架自己的内建路由。
    """
    if not require_identity:
        return
    if REQUEST_USER.get() is None:
        raise MissingIdentity('请求未携带 X-Ilina-Username')


def install_identity_handler(app) -> None:
    """给 FastAPI 应用挂上 MissingIdentity → 401 的异常处理"""

    @app.exception_handler(MissingIdentity)
    async def _missing_identity(request, exc):
        """拿不到请求身份时抛的异常 → 401，不去碰任何数据

        不做兜底：没身份就是请求无效。详见 `MissingIdentity` 的说明。
        """
        return JSONResponse({'error': str(exc)}, status_code=401)

# ─────────────────────────── 请求无效 ───────────────────────────

class MissingIdentity(Exception):
    """请求没带 `X-Ilina-Username`，无法确定数据归属

    由 `server.py` 转成 401，插件里一旦拿不到身份就直接抛它，**什么都不做**。

    ⚠️ 不做兜底。回退到某个固定身份看似方便，实际是把「这个请求无效」悄悄
       变成「所有请求都归同一个人」——并发下所有人的数据合流进一个文件，
       而 `ConfigLoader` 的读改写在没有锁时实测丢失率 93%。宁可当场 401。
    """
