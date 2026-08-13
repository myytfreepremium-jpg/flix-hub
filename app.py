import re
import urllib.parse
from bs4 import BeautifulSoup
from flask import Flask, Response, request, render_template_string
import requests

app = Flask(__name__)

# 🎯 Target Websites Configuration
MAIN_TARGET_URL = "https://new1.hdhub4u.af/"
SEARCH_TARGET_URL = "https://hdmovieschannel.com/"

# 🍿 Branding Configuration
MY_SITE_NAME = "FLIX HUB"
MY_LOGO_URL = "https://i.postimg.cc/RhCWNCYz/1000049150-removebg-preview.png"

# 🎥 External Streaming Domains to Intercept
STREAM_HOSTS = [
    "hdstream4u.com",
    "hubstream.art",
    "streamtape.com",
    "doodstream.com",
]

BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

session = requests.Session()


def apply_perfect_rebranding(html, current_base_url):
    """HTML প্রসেস করে ব্র্যান্ডিং পরিবর্তন, এড রিমুভ এবং লিঙ্কগুলোকে ইন্টারনাল রাউটে রিডাইরেক্ট করে।"""
    soup = BeautifulSoup(html, "html.parser")

    # 🛑 1. Ad networks & Popup regex patterns
    AD_PATTERNS = re.compile(
        r"adsterra|propeller|popads|popcash|exoclick|juicyads|monetag|clksite|bet365|"
        r"onclick|directurl|banner|ad_wrapper|adsbox|sponsored|google_ad|doubleclick|popunder",
        re.I,
    )

    # Filter malicious scripts and ad scripts
    for script in soup.find_all("script"):
        script_code = script.string or ""
        script_src = script.get("src", "")

        if AD_PATTERNS.search(script_code) or AD_PATTERNS.search(script_src):
            script.decompose()
            continue

        if "window.location" in script_code or "location.replace" in script_code:
            if not any(
                keyword in script_code.lower()
                for keyword in ["player", "tab", "cast", "ajax", "show", "hide"]
            ):
                script.decompose()

    # Filter ad iframes
    for iframe in soup.find_all("iframe"):
        src = iframe.get("src", "")
        if AD_PATTERNS.search(src) or "ads" in src.lower():
            iframe.decompose()

    # Remove inline onclick triggers
    for tag in soup.find_all(True):
        if tag.has_attr("onclick"):
            onclick_val = tag["onclick"]
            if (
                "open" in onclick_val
                or "window" in onclick_val
                or AD_PATTERNS.search(onclick_val)
            ):
                del tag["onclick"]

    # Decompose fake notification boxes and ad containers
    for fake_box in soup.find_all(
        class_=re.compile(
            r"notice|alert|announcement|fake|warning|telegram|ad-box|ads-container|popunder",
            re.I,
        )
    ):
        fake_box.decompose()

    # 🎯 2. Convert Relative URLs to Absolute URLs
    for tag, attr in [
        ("img", "src"),
        ("img", "data-src"),
        ("img", "data-lazy-src"),
        ("script", "src"),
        ("iframe", "src"),
        ("link", "href"),
        ("source", "srcset"),
    ]:
        for node in soup.find_all(tag, **{attr: True}):
            val = node[attr]
            if val.startswith("//"):
                node[attr] = "https:" + val
            elif val.startswith("/") and not val.startswith("//"):
                node[attr] = urllib.parse.urljoin(current_base_url, val)

            if tag == "img" and node.has_attr("data-src"):
                node["src"] = node["data-src"]

    # 🎯 3. Header Rebranding with Custom Logo (শুধু লোগো রিপ্লেস হবে)
    for logo_elem in soup.find_all(
        class_=re.compile(r"logo|brand|site-title|header-logo", re.I)
    ):
        logo_elem.clear()
        new_logo = soup.new_tag("a", href="/")
        img_tag = soup.new_tag("img", src=MY_LOGO_URL, alt=MY_SITE_NAME)
        img_tag["style"] = "max-height: 45px; width: auto;"
        new_logo.append(img_tag)
        logo_elem.append(new_logo)

    # 🎯 4. Re-route Search Forms to our /search route
    for form in soup.find_all("form"):
        form["action"] = "/search"
        form["method"] = "GET"
        if form.has_attr("target"):
            del form["target"]

        s_input = form.find("input", {"type": "text"}) or form.find(
            "input",
            {"name": re.compile(r"s|search|q|story|phrase|keyword", re.I)},
        )
        if s_input:
            s_input["name"] = "q"

    # 🎯 5. Stream Intercept & Internal Link Re-routing
    for a in soup.find_all("a", href=True):
        href = a["href"]

        if AD_PATTERNS.search(href):
            a["href"] = "javascript:void(0);"
            continue

        if any(stream_host in href for stream_host in STREAM_HOSTS):
            a["href"] = f"/watch-stream?url={urllib.parse.quote(href)}"
            a["target"] = "_self"
            continue

        if "movie-box.co" in href or "hdmovieschannel" in href:
            parsed = urllib.parse.urlparse(href)
            a["href"] = (
                f"/search-item{parsed.path}"
                + (f"?{parsed.query}" if parsed.query else "")
            )
        elif current_base_url in href and not href.startswith("#"):
            parsed = urllib.parse.urlparse(href)
            a["href"] = (
                parsed.path + (f"?{parsed.query}" if parsed.query else "")
            )

    # 🎯 6. Replace Site Title and References (নাম রিপ্লেস হবে)
    for text_node in soup.find_all(text=True):
        if text_node.parent and text_node.parent.name not in [
            "script",
            "style",
            "title",
        ]:
            if re.search(
                r"movie-box|moviebox|hdhub4u|hdmovieschannel",
                text_node,
                re.IGNORECASE,
            ):
                new_text = re.sub(
                    r"movie-box\.co|movie-box|moviebox|hdhub4u|hdmovieschannel",
                    MY_SITE_NAME,
                    text_node,
                    flags=re.IGNORECASE,
                )
                text_node.replace_with(new_text)

    if soup.title:
        soup.title.string = re.sub(
            r"movie-box\.co|movie-box|moviebox|hdhub4u|hdmovieschannel",
            MY_SITE_NAME,
            soup.title.string,
            flags=re.IGNORECASE,
        )

    return str(soup)


# 📺 7. Anti-Iframe-Block Player Proxy Route
@app.route("/embed-proxy")
def embed_proxy():
    target_url = request.args.get("url", "")
    if not target_url:
        return "No Stream URL provided", 400

    parsed_target = urllib.parse.urlparse(target_url)
    headers = BASE_HEADERS.copy()
    headers["Host"] = parsed_target.netloc
    headers["Referer"] = f"{parsed_target.scheme}://{parsed_target.netloc}/"

    try:
        res = session.get(target_url, headers=headers, timeout=15)
        soup = BeautifulSoup(res.text, "html.parser")

        for tag, attr in [("script", "src"), ("link", "href"), ("img", "src"), ("iframe", "src")]:
            for node in soup.find_all(tag, **{attr: True}):
                val = node[attr]
                if val.startswith("//"):
                    node[attr] = "https:" + val
                elif val.startswith("/") and not val.startswith("//"):
                    node[attr] = urllib.parse.urljoin(target_url, val)

        popup_cleaner = soup.new_tag("script")
        popup_cleaner.string = "window.open = function(){ return null; };"
        if soup.head:
            soup.head.append(popup_cleaner)

        response = Response(str(soup), status=res.status_code, content_type="text/html")
        response.headers.pop("X-Frame-Options", None)
        response.headers.pop("Content-Security-Policy", None)
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    except Exception as err:
        return f"<h3>Player Loading Error: {err}</h3>", 500


# 🎬 Custom Embedded Video Player View
@app.route("/watch-stream")
def watch_stream():
    stream_url = request.args.get("url", "")
    if not stream_url:
        return "Invalid Stream URL", 400

    proxied_embed_url = f"/embed-proxy?url={urllib.parse.quote(stream_url)}"

    player_html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Watch Video - {MY_SITE_NAME}</title>
        <style>
            * {{ box-sizing: border-box; margin: 0; padding: 0; }}
            html, body {{ width: 100%; height: 100%; background-color: #000; overflow: hidden; }}
            .custom-player-header {{
                position: fixed; top: 0; left: 0; width: 100%; height: 55px;
                background-color: #141414; display: flex !important; align-items: center !important;
                justify-content: space-between !important; padding: 0 15px; z-index: 999999;
                border-bottom: 2px solid #222;
            }}
            .custom-player-header img {{ height: 35px; width: auto; display: block; }}
            .custom-back-btn {{
                color: #fff !important; text-decoration: none !important;
                background-color: #E50914 !important; padding: 8px 16px !important;
                border-radius: 4px !important; font-size: 13px !important; font-weight: bold !important;
            }}
            .player-container {{ position: absolute; top: 55px; left: 0; width: 100%; height: calc(100% - 55px); }}
            iframe {{ width: 100%; height: 100%; border: none; }}
        </style>
    </head>
    <body>
        <div class="custom-player-header">
            <a href="/"><img src="{MY_LOGO_URL}" alt="{MY_SITE_NAME}"></a>
            <a href="javascript:history.back()" class="custom-back-btn">← Go Back</a>
        </div>
        <div class="player-container">
            <iframe id="stream-frame" src="{proxied_embed_url}" allowfullscreen allow="autoplay; encrypted-media"></iframe>
        </div>
    </body>
    </html>
    """
    return render_template_string(player_html)


# 🔍 Direct Search Page Proxy (Modified for hdmovieschannel POST method)
@app.route("/search", methods=["GET", "POST"])
def direct_search_mirror():
    query = request.args.get("q", "") or request.form.get("q", "")

    if not query:
        return proxy_engine("")

    # hdmovieschannel এর অরিজিনাল সার্চ এন্ডপয়েন্ট
    target_search_url = f"{SEARCH_TARGET_URL.rstrip('/')}/index.php?do=search"

    headers = BASE_HEADERS.copy()
    headers["Host"] = urllib.parse.urlparse(SEARCH_TARGET_URL).netloc
    headers["Referer"] = SEARCH_TARGET_URL
    headers["Content-Type"] = "application/x-www-form-urlencoded"

    # DataLife Engine (DLE) সার্চের জন্য POST Payload
    payload = {
        "do": "search",
        "subaction": "search",
        "story": query
    }

    try:
        # সার্চ রিকোয়েস্ট পাঠানো হচ্ছে POST মেথডে
        res = session.post(target_search_url, headers=headers, data=payload, timeout=15)
        
        # HTML এ লোগো ও নাম পরিবর্তন করা হচ্ছে
        modified_html = apply_perfect_rebranding(
            res.text, current_base_url=SEARCH_TARGET_URL
        )

        response = Response(
            modified_html, status=res.status_code, content_type="text/html"
        )
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    except Exception as err:
        return (
            f"<div style='text-align:center; padding:50px; color:#E50914; background:#141414;'>"
            f"<h2>⚠️ Connection Error: {err}</h2></div>",
            500,
        )


# 🎬 Movie Details & Next Pages Proxy
@app.route("/search-item/<path:path>", methods=["GET", "POST"])
def direct_movie_mirror(path):
    target_page = urllib.parse.urljoin(SEARCH_TARGET_URL, path)
    if request.query_string:
        target_page += f"?{request.query_string.decode('utf-8')}"

    headers = BASE_HEADERS.copy()
    headers["Host"] = urllib.parse.urlparse(SEARCH_TARGET_URL).netloc
    headers["Referer"] = SEARCH_TARGET_URL

    try:
        if request.method == "POST":
            res = session.post(
                target_page, headers=headers, data=request.form, timeout=15
            )
        else:
            res = session.get(target_page, headers=headers, timeout=15)

        modified_html = apply_perfect_rebranding(
            res.text, current_base_url=SEARCH_TARGET_URL
        )

        response = Response(
            modified_html, status=res.status_code, content_type="text/html"
        )
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response
    except Exception as err:
        return (
            f"<div style='text-align:center; padding:50px; color:#E50914; background:#141414;'>"
            f"<h2>⚠️ Connection Error: {err}</h2></div>",
            500,
        )


# ⚡ AJAX Proxy Handler
@app.route("/engine/ajax/<path:path>", methods=["GET", "POST"])
def ajax_proxy(path):
    target_ajax_url = urllib.parse.urljoin(SEARCH_TARGET_URL, f"engine/ajax/{path}")
    if request.query_string:
        target_ajax_url += f"?{request.query_string.decode('utf-8')}"

    headers = BASE_HEADERS.copy()
    headers["Host"] = urllib.parse.urlparse(SEARCH_TARGET_URL).netloc
    headers["Referer"] = SEARCH_TARGET_URL
    headers["X-Requested-With"] = "XMLHttpRequest"

    try:
        if request.method == "POST":
            res = session.post(target_ajax_url, headers=headers, data=request.get_data(), timeout=15)
        else:
            res = session.get(target_ajax_url, headers=headers, timeout=15)

        response = Response(
            res.content, status=res.status_code, content_type=res.headers.get("Content-Type", "text/plain")
        )
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response
    except Exception as err:
        return Response(str(err), status=500)


# 🌐 Main Homepage Proxy Engine
@app.route("/", defaults={"path": ""}, methods=["GET", "POST", "OPTIONS"])
@app.route("/<path:path>", methods=["GET", "POST", "OPTIONS"])
def proxy_engine(path):
    if request.method == "OPTIONS":
        res = Response()
        res.headers["Access-Control-Allow-Origin"] = "*"
        return res, 200

    target_page = urllib.parse.urljoin(MAIN_TARGET_URL, path)
    if request.query_string:
        target_page += f"?{request.query_string.decode('utf-8')}"

    headers = BASE_HEADERS.copy()
    headers["Host"] = urllib.parse.urlparse(MAIN_TARGET_URL).netloc

    try:
        if request.method == "POST":
            res = session.post(target_page, headers=headers, data=request.get_data(), timeout=15)
        else:
            res = session.get(target_page, headers=headers, timeout=15)

        content_type = res.headers.get("Content-Type", "")

        if "text/html" in content_type:
            modified_html = apply_perfect_rebranding(
                res.text, current_base_url=MAIN_TARGET_URL
            )
            response = Response(modified_html, status=res.status_code, content_type=content_type)
        else:
            response = Response(res.content, status=res.status_code, content_type=content_type)

        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    except requests.exceptions.RequestException as err:
        return (
            f"<div style='text-align:center; padding:50px; color:#E50914; background:#141414;'>"
            f"<h2>⚠️ Connection Error: {err}</h2></div>",
            500,
        )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)