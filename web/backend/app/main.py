"""FastAPI 入口：路由挂载、安全响应头、统一错误格式、启动初始化。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import Admin
from .routers import accounts, auth, dashboard, events, settings as settings_router, tasks
from .security import hash_password

log = logging.getLogger("cpd")
_s = get_settings()


async def _bootstrap() -> None:
    """建表 + 首次管理员初始化。仅在库中无管理员时执行。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    if not _s.bootstrap_admin_password:
        return
    async with SessionLocal() as s:
        exists = (await s.execute(select(Admin).limit(1))).scalar_one_or_none()
        if exists:
            return
        s.add(Admin(username=_s.bootstrap_admin_user,
                    password_hash=hash_password(_s.bootstrap_admin_password)))
        await s.commit()
        log.warning("已创建初始管理员 %s，请登录后立即修改密码并清空 BOOTSTRAP_ADMIN_PASSWORD",
                    _s.bootstrap_admin_user)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """启动时初始化，关闭时释放连接池。"""
    await _bootstrap()
    yield
    await engine.dispose()


app = FastAPI(title="今日校园签到控制台", version="1.0.0",
              lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")

# 仅允许配置的前端来源（开发时是 Vite 端口）
app.add_middleware(
    CORSMiddleware,
    allow_origins=[_s.allowed_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """统一安全响应头。"""
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if _s.production:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


@app.exception_handler(HTTPException)
async def on_http_error(_request: Request, exc: HTTPException):
    """业务异常 → 统一错误结构，前端只认这一种形状。"""
    return JSONResponse(status_code=exc.status_code,
                        content={"error": {"code": f"http_{exc.status_code}",
                                           "message": str(exc.detail)}},
                        headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def on_validation_error(_request: Request, exc: RequestValidationError):
    """输入校验失败 → 400，统一错误格式。"""
    return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST,
                        content={"error": {"code": "validation_error",
                                           "message": "请求参数不合法",
                                           "detail": exc.errors()}})


@app.exception_handler(Exception)
async def on_unhandled(_request: Request, exc: Exception):
    """兜底异常 → 500。不回显堆栈，避免泄漏内部信息。"""
    log.exception("未处理异常: %s", exc)
    return JSONResponse(status_code=500,
                        content={"error": {"code": "internal_error",
                                           "message": "服务器内部错误"}})


@app.get("/health")
async def health():
    """健康检查：进程存活 + 数据库可达。"""
    from sqlalchemy import text
    db_ok = True
    try:
        async with SessionLocal() as s:
            await s.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "db": db_ok}


for r in (auth.router, accounts.router, tasks.router, events.router,
          dashboard.router, settings_router.router):
    app.include_router(r)
