#!/usr/bin/env python3
"""PocketForge server: serves a mobile PWA, proxies a local Forge /
AUTOMATIC1111 WebUI API, saves generated images to a local folder, and
reads PNG embedded generation info (PNG Info). Python standard library
only — no pip installs.

Configuration lives in config.json next to this file (see
config.example.json):
  forge_url   WebUI API base, default http://127.0.0.1:7860
              (the WebUI must be started with --api)
  port        port for this app, default 7862
  save_dir    where generated images are saved (created if missing)
  output_dir  optional: the WebUI output folder, also shown under
              "recent generations" ("" disables it)
  file_prefix saved file name prefix, default "pocketforge_"
"""
import json, base64, os, re, struct, threading, zlib, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))

def _load_config():
    cfg = {
        "forge_url": "http://127.0.0.1:7860",
        "port": 7862,
        "save_dir": os.path.join(os.path.expanduser("~"), "Pictures", "PocketForge"),
        "output_dir": "",
        "file_prefix": "pocketforge_",
    }
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    return cfg

CFG = _load_config()
FORGE = CFG["forge_url"].rstrip("/")
SAVE_DIR = CFG["save_dir"]
OUTPUT_DIR = CFG.get("output_dir") or ""
PREFIX = CFG.get("file_prefix") or "pocketforge_"
STATE = os.path.join(BASE, "state.json")
_lock = threading.Lock()

def next_index():
    with _lock:
        try:
            n = json.load(open(STATE)).get("next", 1)
        except Exception:
            n = 1
        json.dump({"next": n + 1}, open(STATE, "w"))
        return n

def forge_req(method, path, payload=None, timeout=900):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(FORGE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------- LoRA names (slimmed + cached; Forge's raw list can be huge) ----------
_lora_cache = {"names": [], "ts": 0}
def lora_names():
    import time
    if time.time() - _lora_cache["ts"] > 600 or not _lora_cache["names"]:
        res = forge_req("GET", "/sdapi/v1/loras", timeout=180)
        _lora_cache["names"] = sorted((x.get("name", "") for x in res if x.get("name")), key=str.lower)
        _lora_cache["ts"] = time.time()
    return _lora_cache["names"]

# ---------- PNG info ----------
def png_text_chunks(data):
    texts = {}
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return texts
    pos = 8
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        try:
            if ctype == b"tEXt":
                key, _, val = chunk.partition(b"\x00")
                texts[key.decode("latin-1")] = val.decode("utf-8", "replace")
            elif ctype == b"zTXt":
                key, _, rest = chunk.partition(b"\x00")
                if rest[:1] == b"\x00":
                    texts[key.decode("latin-1")] = zlib.decompress(rest[1:]).decode("utf-8", "replace")
            elif ctype == b"iTXt":
                parts = chunk.split(b"\x00", 4)
                if len(parts) == 5:
                    key = parts[0].decode("latin-1")
                    comp = parts[1] == b"\x01"
                    raw = parts[4]
                    if comp:
                        raw = zlib.decompress(raw)
                    texts[key] = raw.decode("utf-8", "replace")
        except Exception:
            pass
        if ctype == b"IEND":
            break
    return texts

def parse_parameters(text):
    out = {"parameters": text}
    if not text:
        return out
    lines = text.split("\n")
    settings_idx = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith("Steps:"):
            settings_idx = i
            break
    body = lines if settings_idx is None else lines[:settings_idx]
    neg_idx = None
    for i, ln in enumerate(body):
        if ln.startswith("Negative prompt:"):
            neg_idx = i
            break
    if neg_idx is None:
        out["prompt"] = "\n".join(body).strip()
        out["negative"] = ""
    else:
        out["prompt"] = "\n".join(body[:neg_idx]).strip()
        neg_first = body[neg_idx][len("Negative prompt:"):].strip()
        out["negative"] = "\n".join([neg_first] + body[neg_idx + 1:]).strip()
    if settings_idx is not None:
        s = lines[settings_idx]
        def grab(key):
            m = re.search(r"(?:^|, )" + re.escape(key) + r": ([^,]+)", s)
            return m.group(1).strip() if m else None
        out["steps"] = grab("Steps")
        out["sampler"] = grab("Sampler")
        out["cfg"] = grab("CFG scale")
        out["seed"] = grab("Seed")
        out["size"] = grab("Size")
        out["model"] = grab("Model")
        out["schedule"] = grab("Schedule type")
    return out

def png_info_from_bytes(data):
    texts = png_text_chunks(data)
    params = texts.get("parameters") or texts.get("Comment") or ""
    info = parse_parameters(params)
    info["keys"] = sorted(texts.keys())
    return info

def recent_files(limit=30):
    items = []
    roots = [("saved", SAVE_DIR)]
    if OUTPUT_DIR:
        roots.append(("output", OUTPUT_DIR))
    for tag, root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _dirs, files in os.walk(root):
            for fn in files:
                if not fn.lower().endswith(".png"):
                    continue
                if tag == "saved" and not fn.startswith(PREFIX):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                items.append({"path": p, "name": fn, "source": tag,
                              "mtime": st.st_mtime, "size": st.st_size})
    items.sort(key=lambda x: x["mtime"], reverse=True)
    items = items[:limit]
    for i, it in enumerate(items):
        it["id"] = i
    return items

_recent_cache = []
def resolve_recent(fid):
    global _recent_cache
    for it in _recent_cache:
        if it["id"] == fid:
            return it
    return None

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        p = os.path.join(BASE, name)
        if not os.path.exists(p):
            return self._send(404, "not found", "text/plain")
        with open(p, "rb") as f:
            self._send(200, f.read(), ctype)

    def do_GET(self):
        global _recent_cache
        path = self.path.split("?")[0]
        qs = {}
        if "?" in self.path:
            for kv in self.path.split("?", 1)[1].split("&"):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    qs[k] = v
        if path in ("/", "/index.html"):
            return self._file("index.html", "text/html; charset=utf-8")
        if path == "/manifest.webmanifest":
            return self._file("manifest.webmanifest", "application/manifest+json")
        if path == "/sw.js":
            return self._file("sw.js", "application/javascript")
        if path == "/icon-192.png":
            return self._file("icon-192.png", "image/png")
        if path == "/icon-512.png":
            return self._file("icon-512.png", "image/png")
        if path == "/api/recent":
            _recent_cache = recent_files()
            pub = [{k: it[k] for k in ("id", "name", "source", "mtime", "size")} for it in _recent_cache]
            return self._send(200, json.dumps(pub))
        if path == "/api/pnginfo-file":
            it = resolve_recent(int(qs.get("id", "-1")))
            if not it:
                return self._send(404, json.dumps({"error": "file not found"}))
            with open(it["path"], "rb") as f:
                return self._send(200, json.dumps(png_info_from_bytes(f.read())))
        if path == "/api/image-file":
            it = resolve_recent(int(qs.get("id", "-1")))
            if not it:
                return self._send(404, "not found", "text/plain")
            with open(it["path"], "rb") as f:
                return self._send(200, f.read(), "image/png")
        if path == "/api/loras":
            try:
                q = qs.get("q", "").lower()
                names = lora_names()
                if q:
                    names = [n for n in names if q in n.lower()]
                return self._send(200, json.dumps([{"name": n} for n in names[:50]]))
            except Exception as e:
                return self._send(502, json.dumps({"error": str(e)}))
        if path.startswith("/api/"):
            api_path = "/sdapi/v1/" + path[len("/api/"):]
            try:
                res = forge_req("GET", api_path, timeout=60)
                return self._send(200, json.dumps(res))
            except Exception as e:
                return self._send(502, json.dumps({"error": str(e)}))
        return self._send(404, "not found", "text/plain")

    def do_POST(self):
        path = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}
        if path == "/api/pnginfo":
            try:
                b64 = payload.get("image", "")
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                return self._send(200, json.dumps(png_info_from_bytes(base64.b64decode(b64))))
            except Exception as e:
                return self._send(400, json.dumps({"error": str(e)}))
        if path == "/api/txt2img":
            try:
                res = forge_req("POST", "/sdapi/v1/txt2img", payload, timeout=1200)
                os.makedirs(SAVE_DIR, exist_ok=True)
                saved = []
                for img_b64 in res.get("images", []):
                    if "," in img_b64:
                        img_b64 = img_b64.split(",", 1)[1]
                    n = next_index()
                    name = f"{PREFIX}{n:05d}.png"
                    with open(os.path.join(SAVE_DIR, name), "wb") as f:
                        f.write(base64.b64decode(img_b64))
                    saved.append(name)
                info = {}
                try:
                    info = json.loads(res.get("info", "{}"))
                except Exception:
                    pass
                return self._send(200, json.dumps({
                    "images": res.get("images", []),
                    "saved": saved,
                    "seed": info.get("seed"),
                }))
            except urllib.error.HTTPError as e:
                return self._send(502, json.dumps({"error": e.read().decode("utf-8", "replace")[:2000]}))
            except Exception as e:
                return self._send(502, json.dumps({"error": str(e)}))
        if path == "/api/interrupt":
            try:
                forge_req("POST", "/sdapi/v1/interrupt", {}, timeout=30)
                return self._send(200, "{}")
            except Exception as e:
                return self._send(502, json.dumps({"error": str(e)}))
        return self._send(404, "not found", "text/plain")

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", CFG["port"]), H).serve_forever()
