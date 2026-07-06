"""
Production readiness check for the qwen3.5 Ollama models.

Verifies Ollama is reachable, ensures every model tag configured in
settings.py is pulled, warms each one into memory with the app's real
num_ctx, and runs an end-to-end health check. Exits 0 only if every
model is ready, so this can gate a deploy (systemd ExecStartPre, CI
step, Docker healthcheck, or a manual pre-launch check).

Run:  cd apps/backend && .venv/bin/python bin/quantization.py
      cd apps/backend && .venv/bin/python bin/quantization.py --skip-pull --keep-alive 1h
"""

import argparse
import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import httpx

from models.base.base_model import NUM_CTX
from settings import settings


def collect_chat_models() -> dict[str, list[str]]:
    roles = {
        "main": settings.main_model,
        "lex": settings.lex_model,
        "vision": settings.vision_model,
        "emergency": settings.emergency_model,
    }
    by_tag: dict[str, list[str]] = {}
    for role, tag in roles.items():
        by_tag.setdefault(tag, []).append(role)
    return by_tag


def check_server(client: httpx.Client, base_url: str) -> list[str]:
    try:
        resp = client.get(f"{base_url}/api/tags", timeout=10.0)
        resp.raise_for_status()
    except httpx.ConnectError:
        print(f"Ollama unreachable at {base_url} - is `ollama serve` running?")
        sys.exit(1)
    except httpx.HTTPError as exc:
        print(f"Ollama returned an error from {base_url}/api/tags: {exc}")
        sys.exit(1)
    return [m["name"] for m in resp.json().get("models", [])]


def pull_model(client: httpx.Client, base_url: str, tag: str) -> bool:
    print(f"  pulling {tag} ...")
    try:
        with client.stream(
            "POST", f"{base_url}/api/pull", json={"model": tag, "stream": True}, timeout=None
        ) as resp:
            resp.raise_for_status()
            last_status = ""
            for line in resp.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    print(f"    error: {data['error']}")
                    return False
                status = data.get("status", "")
                if status != last_status:
                    print(f"    {status}")
                    last_status = status
    except httpx.HTTPError as exc:
        print(f"    pull failed: {exc}")
        return False
    return True


def warm_up_chat_model(
    client: httpx.Client, base_url: str, tag: str, keep_alive: str, timeout: float
) -> float | None:
    start = time.monotonic()
    try:
        resp = client.post(
            f"{base_url}/api/generate",
            json={
                "model": tag,
                "prompt": "",
                "keep_alive": keep_alive,
                "options": {"num_ctx": NUM_CTX},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        print(f"    warm-up failed: {exc}")
        return None
    return time.monotonic() - start


def warm_up_embed_model(
    client: httpx.Client, base_url: str, tag: str, timeout: float
) -> float | None:
    start = time.monotonic()
    try:
        resp = client.post(
            f"{base_url}/api/embed", json={"model": tag, "input": "ping"}, timeout=timeout
        )
        resp.raise_for_status()
        embeddings = resp.json().get("embeddings") or []
        if not embeddings or not embeddings[0]:
            print("    warm-up failed: empty embedding returned")
            return None
    except httpx.HTTPError as exc:
        print(f"    warm-up failed: {exc}")
        return None
    return time.monotonic() - start


def health_check_chat_model(
    client: httpx.Client, base_url: str, tag: str, timeout: float
) -> float | None:
    start = time.monotonic()
    try:
        resp = client.post(
            f"{base_url}/api/chat",
            json={
                "model": tag,
                "stream": False,
                "think": False,
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "options": {"num_ctx": NUM_CTX},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        content = resp.json().get("message", {}).get("content", "")
        if not content.strip():
            print("    health check failed: empty response")
            return None
    except httpx.HTTPError as exc:
        print(f"    health check failed: {exc}")
        return None
    return time.monotonic() - start


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep-alive",
        default="30m",
        help="How long Ollama keeps each chat model resident after warm-up (default: 30m)",
    )
    parser.add_argument(
        "--skip-pull",
        action="store_true",
        help="Skip `ollama pull` for missing models and only warm up + health-check",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=600.0,
        help="HTTP timeout in seconds for warm-up/health-check requests (default: 600)",
    )
    args = parser.parse_args()

    base_url = settings.ollama_native_url
    chat_models = collect_chat_models()
    embed_model = settings.embed_model

    results: list[dict] = []

    with httpx.Client() as client:
        print(f"Checking Ollama at {base_url} ...")
        installed = check_server(client, base_url)
        print(f"  ok, {len(installed)} model(s) installed\n")

        all_tags = list(chat_models.keys()) + [embed_model]
        for tag in all_tags:
            roles = chat_models.get(tag, ["embed"])
            print(f"{tag} ({', '.join(roles)})")
            row = {
                "tag": tag,
                "roles": roles,
                "warm_up": None,
                "health_check": None,
                "ok": False,
            }

            if tag not in installed:
                if args.skip_pull:
                    print("    not installed and --skip-pull set, cannot proceed")
                    results.append(row)
                    continue
                if not pull_model(client, base_url, tag):
                    results.append(row)
                    continue

            if tag == embed_model:
                elapsed = warm_up_embed_model(client, base_url, tag, args.timeout)
                row["warm_up"] = elapsed
                row["health_check"] = elapsed
                row["ok"] = elapsed is not None
            else:
                elapsed = warm_up_chat_model(client, base_url, tag, args.keep_alive, args.timeout)
                row["warm_up"] = elapsed
                if elapsed is not None:
                    hc = health_check_chat_model(client, base_url, tag, args.timeout)
                    row["health_check"] = hc
                    row["ok"] = hc is not None

            print(f"    {'ready' if row['ok'] else 'NOT READY'}\n")
            results.append(row)

    print("Summary")
    print("-------")
    all_ok = True
    for row in results:
        status = "OK" if row["ok"] else "FAIL"
        all_ok = all_ok and row["ok"]
        roles = ", ".join(row["roles"])
        warm = f"{row['warm_up']:.2f}s" if row["warm_up"] is not None else "-"
        health = f"{row['health_check']:.2f}s" if row["health_check"] is not None else "-"
        print(f"  [{status}] {row['tag']:<20} roles={roles:<25} warm-up={warm:<8} health={health}")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
