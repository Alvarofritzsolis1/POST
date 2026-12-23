"""Check the public guide through the local proxy without a login or cookies."""
import sys
from urllib.request import urlopen


def check_guide(base):
    def read(path, types):
        with urlopen(base + path, timeout=5) as response:
            content_type = response.headers.get_content_type()
            if response.status != 200 or content_type not in types:
                raise RuntimeError(f"{path} returned {response.status} ({content_type})")
            data = response.read(256 * 1024)
            if not data:
                raise RuntimeError(f"Empty response for {path}")
            return data

    for path in ("/contratista", "/contratista/"):
        html = read(path, {"text/html"})
        if b'/contratista/guia.js' not in html or b'/contratista/videos.js' not in html:
            raise RuntimeError(f"{path} did not serve the contractor guide")

    read("/contratista/guia.css", {"text/css"})
    for script in ("guia.js", "videos.js"):
        read("/contratista/" + script, {"application/javascript", "text/javascript"})
    video = read("/contratista/videos/inicio.mp4", {"video/mp4"})
    if video[4:8] != b"ftyp":
        raise RuntimeError("Invalid contractor introduction video")
    print("Public contractor guide OK (both URLs, CSS, JavaScript and MP4)")


if __name__ == "__main__":
    check_guide(f"http://127.0.0.1:{int(sys.argv[1])}")
