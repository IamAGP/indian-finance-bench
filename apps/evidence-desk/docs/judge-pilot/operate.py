"""Prepare or supervise a fresh, bounded replication of the published judge protocol."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

PACK = Path(__file__).resolve().parent
APP = PACK.parents[1]
FREE_MODEL = "thinkingmachines/Inkling-2-Mini:peft:65536:free"
REFERENCE_FREEZE_SHA256 = "b1cfcaf91e37ad947bb671ed9a02123590d274c7e5d308c5f38ce855104ed775"
MAX_REQUESTS = 24
WALL_SECONDS = 3600
IDLE_SECONDS = 180

def digest(data):
    return hashlib.sha256(data).hexdigest()

def utc_date():
    return datetime.now(timezone.utc).date().isoformat()

def read_json(path):
    return json.loads(path.read_bytes())

def heartbeat(directory, status):
    target = directory / "watchdog.json"
    temporary = directory / f".watchdog-{os.getpid()}.tmp"
    temporary.write_text(json.dumps({"status":status, "at":time.time()}) + "\n")
    temporary.replace(target)

def verify_frozen_requests(directory):
    original = (PACK / "protocol-freeze.json").read_bytes()
    if digest(original) != REFERENCE_FREEZE_SHA256:
        raise ValueError("Published reference freeze checksum mismatch")
    reference = json.loads(original)
    fresh = (directory / "freeze.json").read_bytes()
    current = json.loads(fresh)
    original_config = reference["configuration"]
    current_config = current["configuration"]
    for field in ("protocolVersion", "model", "reasoningEffort", "temperature", "maxTokens",
                  "requestTimeoutMs", "maxRequests", "ordering", "noRetries", "noPaidFallback",
                  "controlsSha256", "engineSha256", "runnerSha256"):
        if current_config[field] != original_config[field]:
            raise ValueError(f"Replication configuration differs in {field}")
    if current_config["model"] != FREE_MODEL or current_config["maxRequests"] != MAX_REQUESTS:
        raise ValueError("Invalid model or request budget")
    if len(current["cases"]) != MAX_REQUESTS or current["cases"] != reference["cases"]:
        raise ValueError("Frozen characters, images, case membership, prompt or request settings differ")
    for case in current["cases"]:
        for name, key in [("request.json","requestSha256"),("packet.json","packetSha256")]:
            local = directory / case["caseId"] / name
            if digest(local.read_bytes()) != case[key]:
                raise ValueError(f"Frozen artifact differs for {case['caseId']}: {name}")
    return digest(fresh)

def preflight(directory, checked_date):
    if checked_date != utc_date():
        raise ValueError("Verify today's published prices and provide the current UTC date")
    record = {"freezeSha256":verify_frozen_requests(directory), "exactModel":FREE_MODEL,
              "paidModelCapUSD":0, "maxRequests":MAX_REQUESTS, "pricingVerifiedAt":checked_date,
              "pricingSource":"https://thinkingmachines.ai/tinker/pricing/",
              "listedPrefillUSDPerMillion":0, "listedSampleUSDPerMillion":0,
              "priceVerification":"Operator attestation. Account balance not measured.",
              "noRetries":True, "noPaidFallback":True}
    with (directory / "preflight.json").open("x") as file:
        json.dump(record, file, indent=2)
        file.write("\n")
    print("Preflight sealed for up to 24 requests to the exact free endpoint.", flush=True)

def supervise(directory):
    record = read_json(directory / "preflight.json")
    if (record["freezeSha256"] != verify_frozen_requests(directory) or
            record["pricingVerifiedAt"] != utc_date() or record["paidModelCapUSD"] != 0 or
            record["exactModel"] != FREE_MODEL or record["maxRequests"] != MAX_REQUESTS):
        raise ValueError("Fresh, matching free-only preflight required")
    if not os.environ.get("TINKER_API_KEY", "").strip():
        raise ValueError("Supply TINKER_API_KEY privately in the local environment")
    # Acquire once, before touching the shared heartbeat. Reuse could duplicate an uncertain request.
    with (directory / "watchdog-started.json").open("x") as file:
        json.dump({"startedUTC":datetime.now(timezone.utc).isoformat()}, file)
    if (directory / "predictions.jsonl").exists() or any(directory.glob("*/started.json")):
        raise ValueError("This directory already contains model attempts")
    heartbeat(directory, "running")
    process = subprocess.Popen(["node","--import","tsx","scripts/run-judge-pilot.ts","--mode","execute",
                                "--controls","docs/judge-pilot/controls.jsonl","--out",str(directory)], cwd=APP)
    started = last_progress = time.monotonic()
    seen = None
    final_status = "stopped"
    try:
        while process.poll() is None:
            path = directory / "publication_state.json"
            if path.exists():
                try:
                    state = read_json(path)
                except json.JSONDecodeError:
                    state = {}
                marker = (state.get("phase"),state.get("updated_epoch"))
                if all(marker) and marker != seen:
                    last_progress, seen = time.monotonic(), marker
            now = time.monotonic()
            if now - started > WALL_SECONDS or now - last_progress > IDLE_SECONDS:
                raise TimeoutError("Watchdog stopped the run. Preserve outstanding requests as outcome uncertain.")
            heartbeat(directory, "running")
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    except BaseException:
        final_status = "tripped"
        raise
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        heartbeat(directory, final_status)
    return process.returncode

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    check = sub.add_parser("preflight"); check.add_argument("--out",required=True,type=Path)
    check.add_argument("--free-pricing-verified",required=True,metavar="YYYY-MM-DD")
    run = sub.add_parser("run"); run.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    directory = args.out.resolve()
    if args.action == "preflight":
        preflight(directory,args.free_pricing_verified)
        return 0
    return supervise(directory)

if __name__ == "__main__":
    raise SystemExit(main())
