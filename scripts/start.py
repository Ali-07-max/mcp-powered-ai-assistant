import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MCP_SERVERS = [
    ("demo", "enterprise_mcp_assistant.integrations.demo_server", 8001),
    ("postgres", "enterprise_mcp_assistant.integrations.postgres.server", 8002),
    ("crm", "enterprise_mcp_assistant.integrations.crm.server", 8003),
    (
        "google_sheets",
        "enterprise_mcp_assistant.integrations.google_sheets.server",
        8004,
    ),
    ("slack", "enterprise_mcp_assistant.integrations.slack.server", 8005),
]

processes: list[tuple[str, subprocess.Popen]] = []


def wait_for_port(
    name: str,
    port: int,
    process: subprocess.Popen | None = None,
    timeout: int = 60,
) -> None:
    """Wait until a local service accepts TCP connections."""
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(
                f"{name} exited unexpectedly with code {process.returncode}."
            )

        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                print(f"[READY] {name} on port {port}", flush=True)
                return
        except OSError:
            time.sleep(1)

    raise TimeoutError(f"{name} did not become ready on port {port}.")


def start_process(
    name: str,
    command: list[str],
    port: int,
) -> None:
    """Start a child process and wait for its TCP port."""
    print(f"[START] {name}", flush=True)

    process = subprocess.Popen(
        command,
        cwd=ROOT,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    processes.append((name, process))
    wait_for_port(name, port, process)


def stop_processes() -> None:
    """Stop application processes in reverse startup order."""
    for name, process in reversed(processes):
        if process.poll() is None:
            print(f"[STOP] {name}", flush=True)
            process.terminate()

    for name, process in reversed(processes):
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            print(f"[KILL] {name}", flush=True)
            process.kill()
            process.wait()


def main() -> None:
    try:
        print("\n=== Starting PostgreSQL ===", flush=True)
        subprocess.run(
            ["docker", "compose", "up", "-d", "postgres"],
            cwd=ROOT,
            check=True,
        )
        wait_for_port("PostgreSQL", 5433, timeout=90)

        print("\n=== Starting MCP servers ===", flush=True)

        for name, module, port in MCP_SERVERS:
            start_process(
                name,
                [sys.executable, "-m", module],
                port,
            )

        print("\n=== Starting FastAPI ===", flush=True)
        start_process(
            "FastAPI",
            [
                sys.executable,
                "-m",
                "uvicorn",
                "enterprise_mcp_assistant.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            8000,
        )

        frontend = ROOT / "frontend" / "package.json"

        if frontend.exists():
            print("\n=== Starting frontend ===", flush=True)
            start_process(
                "Frontend",
                [
                    "npm",
                    "--prefix",
                    str(ROOT / "frontend"),
                    "run",
                    "dev",
                    "--",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5173",
                    "--strictPort",
                ],
                5173,
            )

        print("\n====================================")
        print("Enterprise MCP Assistant is running.")
        print("Backend:  http://127.0.0.1:8000")
        print("API docs: http://127.0.0.1:8000/docs")

        if frontend.exists():
            print("Frontend: http://127.0.0.1:5173")

        print("Press CTRL+C to stop application servers.")
        print("====================================\n")

        while True:
            for name, process in processes:
                if process.poll() is not None:
                    raise RuntimeError(f"{name} exited with code {process.returncode}.")
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nShutdown requested.", flush=True)

    finally:
        stop_processes()
        subprocess.run(
            ["docker", "compose", "stop", "postgres"],
            cwd=ROOT,
            check=False,
        )
        print("Application stopped.", flush=True)


if __name__ == "__main__":
    main()
