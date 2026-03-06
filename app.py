import re, os, time, base64, subprocess
import requests as req_lib
from flask import Flask, Response, request, stream_with_context

app = Flask(__name__)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
DNS_RESOLVE = "sosplay.net:443:104.21.17.158"

def curl_fetch(url, referer=None, raw=False):
    cmd = ["curl", "-s", "-L", "-k", "-A", UA]
    if referer: cmd += ["-H", "Referer: " + referer]
    if "sosplay.net" in url: cmd += ["--resolve", DNS_RESOLVE]
    cmd.append(url)
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=15)
        return res.stdout if raw else res.stdout.decode('utf-8', errors='replace')
    except: return b"" if raw else ""

def get_real_m3u8(ch_id):
    player_url = f"https://hoca6.com/footy.php?player=desktop&live={ch_id}"
    content = curl_fetch(player_url, "https://sosplay.net/")
    m_func = re.search(r"source:\s*([a-zA-Z0-9]+)\(\)", content)
    if m_func:
        f_name = m_func.group(1)
        m_body = re.search(r"function " + f_name + r"\(\)\s*\{\s*return\(\[(.*?)\]\.join\(\"\"\)", content)
        if m_body:
            parts = [p.strip().replace('"', '').replace("'", "") for p in m_body.group(1).split(',')]
            return "".join(parts).replace('\\/', '/')
    return None

def get_channel_id(slug):
    """Scrape la page de la chaîne pour récupérer le vrai ID hoca6 (serveur 2)."""
    page = curl_fetch("https://sosplay.net" + slug, referer="https://sosplay.net/")
    m = re.search(r'data-embed="/part/Ll\.php\?id=2/(\d+)"', page)
    return m.group(1) if m else None

@app.route("/playlist.m3u")
def playlist():
    html = curl_fetch("https://sosplay.net/livetv-sport-france-streaming-gratuit")
    links = sorted(list(set(re.findall(r'href=["\'](/regardertv-[^"\']+)["\']', html))))
    host = request.host_url.rstrip("/")
    m3u = "#EXTM3U\n"
    for l in links:
        parts = l.split("-")
        # Nom propre sans timestamp et sans "streaming-direct"
        n = " ".join(p for p in parts[1:] if not re.match(r'^\d+h\d+$', p, re.I) and p != "streaming" and p != "direct").upper()
        real_id = get_channel_id(l)
        if not real_id:
            continue
        m3u += f'#EXTINF:-1 tvg-id="{n}",{n}\n{host}/stream.m3u8?ch=ufeed{real_id.zfill(2)}\n'
    return Response(m3u, mimetype="audio/x-mpegurl")

@app.route("/stream.m3u8")
def stream_relay():
    ch = request.args.get("ch")
    real_url = get_real_m3u8(ch)
    if not real_url: return "Not found", 404
    
    # On fetch le vrai M3U8 avec le referer hoca6
    content = curl_fetch(real_url, "https://hoca6.com/")
    if "#EXTM3U" not in content: return "Source error", 502
    
    # On réécrit les segments pour qu ils repassent par nous
    base_url = "/".join(real_url.split("/")[:-1]) + "/"
    lines = []
    for line in content.split("\n"):
        if line and not line.startswith("#"):
            seg_full = line if line.startswith("http") else base_url + line
            # On encode l URL du segment et le referer pour notre routeur
            encoded = base64.b64encode(seg_full.encode()).decode()
            ref_encoded = base64.b64encode(b"https://hoca6.com/").decode()
            lines.append(f"{request.host_url.rstrip('/')}/segment.ts?url={encoded}&ref={ref_encoded}")
        else:
            lines.append(line)
    
    return Response("\n".join(lines), mimetype="application/vnd.apple.mpegurl")

@app.route("/segment.ts")
def segment_relay():
    target = base64.b64decode(request.args.get("url")).decode()
    referer = base64.b64decode(request.args.get("ref")).decode()
    def generate():
        try:
            with req_lib.get(target, headers={"User-Agent": UA, "Referer": referer},
                             stream=True, verify=False, timeout=15) as r:
                for chunk in r.iter_content(chunk_size=64*1024):
                    if chunk:
                        yield chunk
        except Exception:
            return
    return Response(stream_with_context(generate()), mimetype="video/mp2t")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
