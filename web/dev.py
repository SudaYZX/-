"""Run the two local test portals with their own session issuer and workers."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
HOST = "127.0.0.1"
PORTS = {"customer-service": 18100, "edu-service": 18101, "ai-service": 18102,
         "student": 5183, "staff": 5184}


def python_for(service):
    env = ROOT / service / ".venv"
    return str(env / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


def prepare_schema(service):
    # Executed in the service's own venv with search_path limited to the demo schema.
    sys.path.insert(0, os.getcwd())
    from sqlalchemy import text
    from src.common.event_loop import run_async
    from src.app.models.models import Base
    if service == "customer-service":
        from src.infrastructure.db import engine
    else:
        from src.infrastructure.db import async_engine as engine

    async def create_tables():
        async with engine.begin() as conn:
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS edu_portal_demo"))
            if await conn.scalar(text("SELECT current_schema()")) != "edu_portal_demo":
                raise RuntimeError("Unexpected PostgreSQL schema")
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()
    run_async(create_tables())


def ensure_env_files():
    """启动前检查各服务是否已有 .env（密钥不入库，必须本地生成）。"""
    missing = [
        name for name in ("customer-service", "ai-service", "edu-service")
        if not (ROOT / name / ".env").exists()
    ]
    if missing:
        raise SystemExit(
            "以下服务缺少 .env：\n  " + "\n  ".join(missing)
            + "\n\n请先复制样例并填写：\n"
            + "\n".join(f"  cp {name}/.env.example {name}/.env" for name in missing)
            + "\n\n密钥生成：python -c \"import secrets;print(secrets.token_urlsafe(48))\""
        )


def main():
    ensure_env_files()
    for port in PORTS.values():
        with socket.socket() as probe:
            try:
                probe.bind((HOST, port))
            except OSError:
                raise SystemExit(f"端口 {port} 已被占用，请检查是否已启动测试环境。") from None

    key = secrets.token_urlsafe(48)
    service_key = secrets.token_urlsafe(48)
    internal_token = secrets.token_urlsafe(32)
    processes = []
    logs = WEB / "logs"
    logs.mkdir(exist_ok=True)
    environment = {**os.environ, "PYTHONIOENCODING":"utf-8", "API_HOST":HOST,
                   "JWT_SECRET":key, "JWT_ALGORITHM":"HS256",
                   "EDU_SERVICE_JWT_SECRET":service_key,
                   "INTERNAL_SERVICE_TOKEN":internal_token,
                   "PGOPTIONS":"-c search_path=edu_portal_demo",
                   "REDIS_CHANNEL_PREFIX":"edu_portal_demo:"}
    def url(service):
        return f"http://{HOST}:{PORTS[service]}"

    opener = build_opener(ProxyHandler({}))
    def launch(name, args, cwd, env, health):
        log_path = logs / (name + ".log")
        with log_path.open("w", encoding="utf-8") as log:
            proc = subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=log)
        processes.append(proc)
        for _ in range(120):
            if proc.poll() is not None:
                break
            try:
                with opener.open(url(name) + health, timeout=1) as response:
                    if response.status == 200:
                        return
            except OSError:
                pass
            time.sleep(.25)
        raise SystemExit(f"{name} 启动失败，详情见 {log_path}")

    try:
        for name in ("edu-service", "ai-service", "customer-service"):
            env = {**environment, "API_PORT":str(PORTS[name]),
                   "BUSINESS_BASE_URL":url("edu-service")+"/api/v1", "EDU_SERVICE_URL":url("edu-service")+"/api/v1",
                   "AI_SERVICE_URL":url("ai-service")}
            if name in ("ai-service", "customer-service"):
                subprocess.run([python_for(name), __file__, "--prepare", name], cwd=ROOT/name, env=env, check=True)
            launch(name, [python_for(name), "-m", "src.main"], ROOT/name, env, "/openapi.json")

        for portal in ("student","staff"):
            args = ["node","node_modules/vite/bin/vite.js"]
            if "--preview" in sys.argv:
                args.append("preview")
            args.extend(["--configLoader","native","--mode",portal])
            env = {**os.environ, "EDU_LOCAL_SESSION_KEY":key, "CUSTOMER_SERVICE_URL":url("customer-service"),
                   "EDU_SERVICE_URL":url("edu-service"), "AI_SERVICE_URL":url("ai-service")}
            launch(portal, args, WEB, env, "/")
        print(f"学员端 {url('student')}/    客服端 {url('staff')}/", flush=True)
        while all(proc.poll() is None for proc in processes):
            time.sleep(1)
        raise SystemExit(f"服务意外退出，详情见 {logs}")
    finally:
        for proc in reversed(processes):
            if proc.poll() is None:
                proc.terminate()
        for proc in processes:
            proc.wait()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        prepare_schema(sys.argv[2])
    else:
        try:
            main()
        except KeyboardInterrupt:
            pass
