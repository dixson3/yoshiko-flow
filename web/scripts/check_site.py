"""REQ-WEB-001 / REQ-YF-DOC-009. Offline build and mounted artifact checks."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import urlopen

BASE = "https://dixson3.github.io/yoshiko-flow"


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.content = ""
        self.ids = set()
        self.links = []
        self.metadata = []
        self.feed(body)

    def handle_data(self, data):
        self.content += data

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.add(fields["id"])
        if fields.get("property") == "og:url" or fields.get("rel") == "canonical":
            self.metadata.append(fields.get("content") or fields.get("href"))
        for key in ("href", "src", "action", "poster"):
            if key in fields:
                self.links.append(fields[key])


def installer(root, staged):
    data = (root / "install.sh").read_bytes()
    assert (
        data == staged.read_bytes()
        and data.startswith(b"#!")
        and b"placeholder" not in data[:256].lower()
    ), "invalid installer mirror"


def crawl(root, base):
    mount = urlsplit(base)
    pages = {}
    for path in root.rglob("*.html"):
        body = path.read_text()
        assert (
            "yoshikoflow.sh" not in body and "/yoshiko-flow/yoshiko-flow/" not in body
        ), path
        pages[path] = Page(body)
    assert any((root / "skills").glob("*/index.html"))
    for name in ["index.html", "install/index.html", "skills/index.html", "404.html"]:
        assert root / name in pages, name
    for sheet in root.rglob("*.css"):
        for link in re.findall(
            r"""url\(\s*['"]?([^)'"\s]+)""", sheet.read_text(), re.I
        ):
            target = urlsplit(
                urljoin(base + "/" + sheet.relative_to(root).as_posix(), link)
            )
            if (
                target.scheme == "data"
                or target.netloc != mount.netloc
                or link.startswith("#")
            ):
                continue
            assert target.path.startswith(mount.path + "/"), (sheet, link)
            assert (root / unquote(target.path[len(mount.path) + 1 :])).is_file(), (
                sheet,
                link,
            )
    for path, page in pages.items():
        location = base + "/" + str(path.relative_to(root)).removesuffix("index.html")
        if base:
            assert page.metadata == [location, location], (path, page.metadata)
        if path.name == "404.html":
            location = base + "/missing/nested/path/"
        for link in page.links:
            target = urlsplit(urljoin(location, link))
            if (
                target.scheme in ("data", "mailto", "tel")
                or target.netloc != mount.netloc
            ):
                continue
            assert target.scheme == mount.scheme and target.path.startswith(
                mount.path + "/"
            ), (path, link)
            local = root / unquote(target.path[len(mount.path) + 1 :])
            if link.startswith("#"):
                local = path
            if local.is_dir():
                local /= "index.html"
            assert local.is_file(), (path, link)
            if target.fragment and local in pages:
                assert unquote(target.fragment) in pages[local].ids, (path, link)
    if base:
        for name in ["index.html", "install/index.html"]:
            assert base + "/install.sh | sh" in pages[root / name].content
        assert f"Sitemap: {base}/sitemap.xml" in (root / "robots.txt").read_text()
        locations = re.findall(r"<loc>(.*?)</loc>", (root / "sitemap.xml").read_text())
        assert locations
        for url in locations:
            assert (
                url.startswith(base + "/")
                and root / url.removeprefix(base + "/") / "index.html" in pages
            ), url


class MountedSite(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/yoshiko-flow/"):
            self.send_error(404)
            return
        self.path = self.path.removeprefix("/yoshiko-flow")
        if not Path(self.translate_path(self.path)).exists():
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write((Path(self.directory) / "404.html").read_bytes())
            return
        super().do_GET()

    def log_message(self, format, *args):
        pass


def check_mount(root):
    from functools import partial

    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(MountedSite, directory=str(root))
    ) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            try:
                urlopen(origin + "/yoshiko-flow/missing/nested/path/", timeout=5)
            except HTTPError as error:
                assert (
                    error.code == 404
                    and error.read() == (root / "404.html").read_bytes()
                )
            else:
                raise AssertionError("missing route did not return 404")
            for path in root.rglob("*"):
                if path.is_file():
                    url = f"http://127.0.0.1:{server.server_port}/" + str(
                        path.relative_to(root.parent)
                    ).removesuffix("index.html")
                    with urlopen(url, timeout=5) as response:
                        assert response.read() == path.read_bytes(), path
        finally:
            server.shutdown()
            thread.join()


def test_site(pelican):
    sys.path.insert(0, str(Path.cwd()))
    from pelicanconf import project_links

    sample = '<code>&lt;a href="/literal/"&gt;</code><a href="/yoshiko-flow/ok/"><img src="/asset"><a href="//example.org">'
    expected = sample.replace('src="/asset"', f'src="{BASE}/asset"')
    assert project_links(sample, BASE) == project_links(expected, BASE) == expected
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        checkout = Path(tmp).resolve()
        source = Path.cwd().parent
        for name in ["web", "skills"]:
            shutil.copytree(
                source / name,
                checkout / name,
                ignore=shutil.ignore_patterns(
                    "output", "output-validate", ".venv", "__pycache__", checkout.name
                ),
            )
        web = checkout / "web"
        staged = web / "content/extra/install.sh"
        # A local curl stub accepts only the manifest and the exact pinned asset.
        stub = checkout / "curl"
        stub.write_text("""#!/bin/sh
case "$5" in
  */releases/latest/download/dist-manifest.json) cp "$MANIFEST" "$7" ;;
  */releases/download/v1.2.3/yf-installer.sh.sha256) cp "$SIDECAR" "$7" ;;
  */releases/download/v1.2.3/yf-installer.sh) cp "$FIXTURE" "$7" ;;
  *) exit 1 ;;
esac
""")
        stub.chmod(0o755)
        fixture = checkout / "fixture"
        manifest = checkout / "manifest.json"
        sidecar = checkout / "checksum"
        artifact = {"kind": "installer"}

        def write_manifest():
            manifest.write_text(
                json.dumps(
                    {
                        "announcement_tag": "v1.2.3",
                        "artifacts": {"yf-installer.sh": artifact},
                    }
                )
            )

        write_manifest()
        offline = dict(
            os.environ,
            MANIFEST=str(manifest),
            SIDECAR=str(sidecar),
            PATH=f"{checkout}:{os.environ['PATH']}",
            FIXTURE=str(fixture),
            OUT=str(staged),
        )
        for data in [
            None,
            b"#!/bin/sh\n# placeholder",
            b"<html>404</html>",
            b"#!/bin/sh\n# offline fixture\nexit 42\n",
        ]:
            if data is not None:
                fixture.write_bytes(data)
            stage = subprocess.run(
                ["./scripts/sync_installer.sh"],
                cwd=web,
                env=offline,
                capture_output=True,
            )
            assert (stage.returncode == 0) == (
                data == b"#!/bin/sh\n# offline fixture\nexit 42\n"
            ), stage.stderr
        assert staged.read_bytes() == fixture.read_bytes()
        digest = hashlib.sha256(fixture.read_bytes()).hexdigest()

        def check_digest(valid):
            write_manifest()
            result = subprocess.run(
                ["./scripts/sync_installer.sh"],
                cwd=web,
                env=offline,
                capture_output=True,
            )
            assert (result.returncode == 0) == valid, result.stderr

        for value in ["bad", "0" * 64, digest]:
            artifact["checksums"] = {"sha256": value}
            check_digest(value == digest)
        artifact["checksum"] = "yf-installer.sh.sha256"
        check_digest(False)
        sidecar.write_text("0" * 64)
        check_digest(False)
        sidecar.write_text(digest)
        check_digest(True)
        for config, base in [("pelicanconf.py", ""), ("publishconf.py", BASE)]:
            env = dict(
                os.environ,
                PUBLISH_URL=BASE + "/",
                YOSHIKOFLOW_GA_MEASUREMENT_ID="G-TEST12345",
            )
            root = web / ("yoshiko-flow" if base else "output")
            subprocess.run(
                [pelican, "content", "-s", config, "-o", str(root)],
                cwd=web,
                env=env,
                check=True,
            )
            assert ("G-TEST12345" in (root / "index.html").read_text()) == bool(base)
            crawl(root, base)
        check_mount(root)
        installer(root, staged)
        for bad in [b"", b"#!/bin/sh\n# placeholder", b"#!/bin/sh\nexit 0"]:
            (root / "install.sh").write_bytes(bad)
            try:
                installer(root, staged)
            except AssertionError:
                continue
            raise AssertionError("bad installer accepted")
        (root / "install.sh").write_bytes(staged.read_bytes())
        for name, content in [
            ("bad.css", "a{background:url(/missing.png)}"),
            ("index.html", '<form action="/missing/">'),
            ("index.html", '<a href="/install/">escaped</a>'),
        ]:
            path = root / name
            saved = path.read_bytes() if path.exists() else b""
            path.write_bytes(saved + content.encode())
            try:
                crawl(root, BASE)
            except AssertionError:
                pass
            else:
                raise AssertionError(f"accepted {content}")
            path.write_bytes(saved)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Site checks require Python assertions")
    if sys.argv[1] == "--test":
        test_site(sys.argv[2])
    else:
        output = Path(sys.argv[1])
        installer(
            output, Path(__file__).resolve().parents[1] / "content/extra/install.sh"
        )
        crawl(output, os.getenv("PUBLISH_URL", BASE).rstrip("/"))
