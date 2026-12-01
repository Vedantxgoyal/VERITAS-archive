"""Download the SEC files needed to count dataset v2 cases (LABEL_RULES.md section 8).

The SEC asks automated clients to name themselves with a contact email. It is read from the
VERITAS_SEC_UA environment variable ("name email") and is never written to disk.

    python ml/dataset/v2/download_sec.py
"""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

SEC_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "sec"
SUBMISSIONS_URL = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
FSDS_URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip"
QUARTERS = [f"{year}q{q}" for year in range(2011, 2021) for q in range(1, 5)]
MANIFEST = SEC_DIR / "downloads.json"


def fetch(url: str, target: Path, user_agent: str) -> dict:
    partial = target.with_suffix(".part")
    digest, size = hashlib.sha256(), 0
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=120) as response, open(partial, "wb") as out:  # noqa: S310
        expected = int(response.headers["Content-Length"])
        for block in iter(lambda: response.read(1 << 20), b""):
            out.write(block)
            digest.update(block)
            size += len(block)
    if size != expected or not zipfile.is_zipfile(partial):
        partial.unlink()
        raise OSError(f"incomplete or invalid download: {url} ({size} of {expected} bytes)")
    partial.replace(target)
    return {"url": url, "bytes": size, "sha256": digest.hexdigest(),
            "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds")}


def fetch_with_retry(url: str, target: Path, user_agent: str, attempts: int = 5) -> dict:
    """Retries dropped connections only; a refusal from the server (HTTP error) stops at once."""
    for attempt in range(1, attempts + 1):
        try:
            return fetch(url, target, user_agent)
        except urllib.error.HTTPError:
            raise
        except OSError as error:
            if attempt == attempts:
                raise
            print(f"{target.name}: attempt {attempt} failed ({error}); waiting", flush=True)
            time.sleep(15 * attempt)
    raise AssertionError("unreachable")


def main() -> None:
    user_agent = os.environ.get("VERITAS_SEC_UA", "")
    if "@" not in user_agent:
        raise SystemExit('set VERITAS_SEC_UA to "name email" (the SEC requires a contact)')
    SEC_DIR.mkdir(parents=True, exist_ok=True)
    done = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    wanted = [(f"fsds_{q}.zip", FSDS_URL.format(quarter=q)) for q in QUARTERS]
    wanted.append(("submissions.zip", SUBMISSIONS_URL))
    for name, url in wanted:
        if name in done and (SEC_DIR / name).exists():
            continue
        done[name] = fetch_with_retry(url, SEC_DIR / name, user_agent)
        MANIFEST.write_text(json.dumps(done, indent=2) + "\n")
        print(f"{name}: {done[name]['bytes']:,} bytes", flush=True)
        time.sleep(0.5)
    print(f"{len(done)} files, {sum(d['bytes'] for d in done.values()):,} bytes")


if __name__ == "__main__":
    main()
