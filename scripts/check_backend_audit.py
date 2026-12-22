"""Fail closed on incomplete audits, new advisories or unverified mitigations."""
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import subprocess


def check(report, status, today):
    deps = report.get("dependencies") if isinstance(report, dict) else report
    if not isinstance(deps, list) or not deps:
        raise SystemExit("Missing audit results")
    if any(not isinstance(d, dict) or "skip_reason" in d or not d.get("name")
           or not d.get("version") or not isinstance(d.get("vulns"), list) for d in deps):
        raise SystemExit("Backend dependency audit incomplete")
    findings = [(d, v) for d in deps for v in d["vulns"]]
    print(f"Backend advisory records: {len(findings)}")
    if not findings and status == 0:
        return
    if status != 1 or len(findings) != 1:
        raise SystemExit("Backend dependency audit blocked")
    package, advisory = findings[0]
    # Temporary, artifact-specific mitigation. Require upgrade once a fix is listed.
    if not (today < date(2027, 1, 22)
            and package["name"].lower() == "pillow" and package["version"] == "13.0.0"
            and advisory.get("id") in {"GHSA-rr9w-vmjp-9cg9", "CVE-2026-137940"}
            and advisory.get("fix_versions") == []):
        raise SystemExit("Backend dependency audit blocked")
    print("::warning::One advisory requires proof of component removal in the runtime image")
    subprocess.run(["docker", "build", "-f", "apps/backend/Dockerfile",
                    "-t", "galant-audit-runtime", "."], check=True)
    subprocess.run(["docker", "run", "--rm", "--network=none", "--read-only",
                    "galant-audit-runtime", "python", "-c", RUNTIME_CHECK], check=True)


RUNTIME_CHECK = """
from importlib.util import find_spec
from io import BytesIO
from PIL import Image, ImageOps, ImageEnhance, __version__
import pytesseract
if __version__ != "13.0.0" or find_spec("PIL._imagingmath") is not None:
    raise SystemExit("Runtime mitigation missing")
buffer = BytesIO()
Image.new("RGB", (16, 16), "white").save(buffer, "PNG")
buffer.seek(0)
with Image.open(buffer) as im:
    gray = ImageOps.grayscale(im)
    if ImageEnhance.Contrast(gray).enhance(1.5).getpixel((0, 0)) != 255:
        raise SystemExit("Image processing regression")
print("Runtime verified without the affected native extension")
"""


if __name__ == "__main__":
    path = Path(os.environ["RUNNER_TEMP"]) / "cyber-pip.json"
    try:
        report = json.loads(path.read_text())
    except (OSError, ValueError):
        raise SystemExit("Dependency scanner unavailable or invalid report") from None
    check(report, int(os.environ["AUDIT_STATUS"]), datetime.now(timezone.utc).date())
    print("Backend dependency gate passed")
