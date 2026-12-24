"""Serve only the SkyArc atlas to this Mac's Wi-Fi subnet until stopped."""
import base64
import ipaddress
import json
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


def resources(html):
    # Safari can stream the compressed layers directly, avoiding a large inline
    # base64 allocation and the need for a browser-side gzip implementation.
    document = html.read_text(encoding="utf8")
    match = re.search(r'<script type="application/octet-stream" id="packed">(.+?)</script>', document)
    terrain, features, coast = (base64.b64decode(s, validate=True) for s in json.loads(match[1]))
    document = document[:match.start()] + document[match.end():]
    begin = document.index('async function unpack(b64)')
    end = document.index(' if(g.length!==N*N*4)', begin)
    document = document[:begin] + """async function layer(url){
 const response=await fetch(url)
 if(!response.ok)throw Error('无法获取地图数据')
 return new Uint8Array(await response.arrayBuffer())
}
async function start(){
 const [g,v,shore]=await Promise.all([layer('/terrain'),layer('/features'),layer('/coast')])
""" + document[end:]
    return {"/": (document.encode(), "text/html; charset=utf-8", False),
            "/coast": (coast, "application/octet-stream", True),
            "/terrain": (terrain, "application/octet-stream", True),
            "/features": (features, "application/json", True)}


def catalog(root):
    public = {
        "index.html": "text/html; charset=utf-8", "index.json": "application/json",
        "viewer.js": "text/javascript; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
        "components.json.gz": "application/json",
    }
    if not root.is_dir() or root.is_symlink():
        return {}
    for asset in json.loads((root / "index.json").read_text(encoding="utf-8")):
        code = str(int(asset["id"]))
        if asset["kind"] == "sheet":
            public[code + "-atlas.png"] = "image/png"
        else:
            public[code + ".webp"] = "image/webp"
            if asset["kind"] == "city":
                public[code + ".city.gz"] = "application/json"
            else:
                public[code + ".mesh.gz"] = "application/octet-stream"
        if asset.get("hd"):
            public[code + ".hd.gz"] = "application/octet-stream"
        if asset["n"]:
            public[code + ".pts.gz"] = "application/octet-stream"
        if "tree" in asset:
            for tile in ["side", "top", "side-far", "top-far"]:
                public[code + "-" + tile + ".png"] = "image/png"
    routes = {}
    for name, mime in public.items():
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(name)
        routes["/catalog/" + name] = (path, mime, name.endswith(".gz"))
    routes["/catalog"] = routes["/catalog/"] = routes["/catalog/index.html"]
    return routes


def comparison(root):
    # Only the numbered simulator views and the self-contained gallery page.
    if not root.is_dir() or root.is_symlink():
        return {}
    page = root / "index.html"
    if not page.is_file() or page.is_symlink():
        return {}
    prefix = "/" + root.name + "/"
    routes = {prefix: (page, "text/html; charset=utf-8", False)}
    for file in root.glob("*.jpg"):
        if re.fullmatch(r"(77[2-5]|80[1-8]|81[89]|82[0-3])-(?:[0-9]{2}|dusk|sea)\.jpg", file.name) and file.is_file() and not file.is_symlink():
            routes[prefix + file.name] = (file, "image/jpeg", False)
    movie = root / "824-traffic.mov"
    if movie.is_file() and not movie.is_symlink():
        routes[prefix + movie.name] = (movie, "video/quicktime", False)
    return routes


class AtlasHandler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.respond(False)

    def do_GET(self):
        self.respond(True)

    def movie(self, path, body):
        # Safari probes the first bytes before requesting the movie index.
        size = path.stat().st_size
        first, last = 0, size - 1
        requested = self.headers.get("Range", "")
        m = re.fullmatch(r"bytes=([0-9]{1,16})-([0-9]{0,16})", requested)
        if m:
            first = int(m[1])
            if m[2]:
                last = min(last, int(m[2]))
            if first > last:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
        self.send_response(206 if m else 200)
        if m:
            self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Type", "video/quicktime")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, no-cache")
        remaining = last - first + 1
        self.send_header("Content-Length", str(remaining))
        self.end_headers()
        if body:
            with path.open("rb") as stream:
                stream.seek(first)
                try:
                    while remaining:
                        part = stream.read(min(262144, remaining))
                        if not part:
                            break
                        self.wfile.write(part)
                        remaining -= len(part)
                except (BrokenPipeError, ConnectionResetError):
                    pass

    def respond(self, body):
        route = urlsplit(self.path).path
        if route in ("/index.html", "/SkyArc-Atlas.html", "/editor", "/editor/", "/SkyArc-Editor.html"):
            route = "/"
        if route not in files:
            self.send_error(404)
            return
        payload, mime, compressed = files[route]
        if mime == "video/quicktime":
            return self.movie(payload, body)
        if isinstance(payload, Path):
            stat = payload.stat()
            tag = '"%x-%x"' % (stat.st_mtime_ns,stat.st_size)
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self.end_headers()
                return
            size = stat.st_size
            if body:
                payload = payload.read_bytes()
        else:
            tag = None
            size = len(payload)
        self.send_response(200)
        if tag:
            self.send_header("ETag", tag)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        if compressed:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", "private, no-cache" if tag else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if body:
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    def verify_request(self, request, address):
        return ipaddress.ip_address(address[0]) in network


if __name__ == "__main__":
    def ipconfig(*parts):
        return subprocess.check_output(["/usr/sbin/ipconfig", *parts], text=True).strip()
    ip = ipconfig("getifaddr", "en0")
    network = ipaddress.ip_network(ip + "/" + ipconfig("getoption", "en0", "subnet_mask"), strict=False)
    files = resources(Path(sys.argv[1]))
    files.update(catalog(Path(sys.argv[1]).parent / "catalog"))
    files.update(comparison(Path(sys.argv[1]).parent / "duo104"))
    files.update(comparison(Path(sys.argv[1]).parent / "duo105"))
    with Server((ip, 8765), AtlasHandler) as server:
        print(f"http://{ip}:8765/", flush=True)
        server.serve_forever()
