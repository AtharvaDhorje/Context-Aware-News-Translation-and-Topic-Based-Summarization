import os
import tempfile
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

from src.nlp_utils import SUPPORTED_LANGUAGES, TOPICS, clean_text, process_news

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ALLOWED_EXTENSIONS = {"txt", "md", "csv", "html", "htm"}

# Serverless-safe upload folder (falls back to system temp dir on read-only filesystems like Vercel)
_default_upload_dir = os.path.join(BASE_DIR, "uploads")
try:
    os.makedirs(_default_upload_dir, exist_ok=True)
    UPLOAD_FOLDER = _default_upload_dir
except OSError:
    UPLOAD_FOLDER = os.path.join(tempfile.gettempdir(), "nlp_news_uploads")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "nlp-news-app-secret-key")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload limit


def allowed_file(filename):
    return bool(filename) and "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def decode_uploaded_bytes(raw_bytes, filename=""):
    """Safely decode uploaded text/HTML files across common encodings."""
    if not raw_bytes:
        return ""
    text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw_bytes.decode("utf-8", errors="replace")

    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""
    if ext in ("html", "htm"):
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
    return clean_text(text)


def normalize_url(url):
    """Normalize and validate an HTTP/HTTPS URL."""
    url = (url or "").strip()
    if not url:
        return None, "Please enter a valid URL."
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in parsed.netloc:
        return None, "Invalid URL format. Please enter a valid http:// or https:// web address."
    return url, None


def fetch_article_from_url(url):
    """
    Fetch and extract clean article text and title from a website URL.
    Returns (article_text, error_message, article_title).
    """
    normalized, err = normalize_url(url)
    if err:
        return None, err, None

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        response = requests.get(normalized, headers=headers, timeout=12, allow_redirects=True)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        return None, "The website timed out while fetching the article. Try pasting the article text directly.", None
    except requests.exceptions.ConnectionError:
        return None, "Could not connect to the website (check your internet connection or the URL).", None
    except requests.exceptions.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "error"
        return None, f"The website refused the request (HTTP {code}). Some sites block automated fetching—try pasting the text instead.", None
    except Exception as exc:
        return None, f"Could not fetch URL: {exc}", None

    content_type = (response.headers.get("Content-Type") or "").lower()
    if "text/plain" in content_type:
        plain = clean_text(response.text)
        if not plain:
            return None, "The URL returned an empty text document.", None
        return plain, None, normalized

    if response.encoding is None or response.encoding.lower() == "iso-8859-1":
        response.encoding = response.apparent_encoding or "utf-8"

    soup = BeautifulSoup(response.text, "html.parser")

    # Extract article title before pruning tags
    title = None
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if og_title and og_title.get("content"):
        title = og_title["content"].strip()
    if not title:
        h1 = soup.find("h1")
        if h1 and h1.get_text(strip=True):
            title = h1.get_text(strip=True)
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()

    # Capture meta description as last-resort fallback
    meta_desc = ""
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        meta = soup.find("meta", attrs=attrs)
        if meta and meta.get("content"):
            meta_desc = meta["content"].strip()
            break

    # Remove non-article boilerplate elements
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "iframe", "svg", "button"]):
        tag.decompose()

    article_text = ""

    # Strategy 1: <article> tag paragraphs or text
    article_tag = soup.find("article")
    if article_tag:
        p_texts = [p.get_text(" ", strip=True) for p in article_tag.find_all("p") if len(p.get_text(strip=True)) > 25]
        article_text = "\n".join(p_texts) if len(" ".join(p_texts).split()) >= 30 else article_tag.get_text(separator=" ", strip=True)

    # Strategy 2: <main> or [role="main"]
    if len(article_text.split()) < 40:
        main_tag = soup.find("main") or soup.find(attrs={"role": "main"})
        if main_tag:
            p_texts = [p.get_text(" ", strip=True) for p in main_tag.find_all("p") if len(p.get_text(strip=True)) > 25]
            candidate = "\n".join(p_texts) if p_texts else main_tag.get_text(separator=" ", strip=True)
            if len(candidate.split()) > len(article_text.split()):
                article_text = candidate

    # Strategy 3: All meaningful <p> tags across the page
    if len(article_text.split()) < 40:
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p") if len(p.get_text(strip=True)) > 25]
        candidate = "\n".join(paragraphs)
        if len(candidate.split()) > len(article_text.split()):
            article_text = candidate

    # Strategy 4: Meta description fallback
    if not article_text.strip() and meta_desc:
        article_text = meta_desc

    article_text = clean_text(article_text)
    if not article_text:
        return None, "Could not extract readable article text from the provided URL. Try pasting the article text directly.", title

    return article_text, None, title


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        url = request.form.get("url", "").strip()
        text = request.form.get("text", "").strip()
        file = request.files.get("file")
        target_lang = request.form.get("target_lang", "fr").strip().lower()
        topic = request.form.get("topic", "auto").strip().lower()
        translate_stage = request.form.get("translate_stage", "after").strip().lower()

        article_title = None
        source_url = None

        # Priority 1: URL input
        if url:
            normalized_url, norm_err = normalize_url(url)
            if norm_err:
                flash(norm_err, "danger")
                return redirect(url_for("index"))
            fetched_text, fetch_error, article_title = fetch_article_from_url(normalized_url)
            if fetch_error:
                flash(fetch_error, "danger")
                return redirect(url_for("index"))
            text = fetched_text
            source_url = normalized_url
        # Priority 2: File upload
        elif file and file.filename:
            if not allowed_file(file.filename):
                flash("Unsupported file type. Please upload a .txt, .md, .csv, or .html file.", "danger")
                return redirect(url_for("index"))
            filename = secure_filename(file.filename)
            raw_bytes = file.read()
            text = decode_uploaded_bytes(raw_bytes, filename=filename)
            if not text:
                flash("The uploaded file appears to be empty.", "danger")
                return redirect(url_for("index"))
            article_title = filename
        # Priority 3: Direct text (keep raw line breaks & formatting for AI/citation detection)
        elif text:
            if not clean_text(text):
                flash("Please provide non-empty article text.", "danger")
                return redirect(url_for("index"))
        else:
            flash("Please provide a website URL, paste article text, or upload a .txt file.", "danger")
            return redirect(url_for("index"))

        try:
            nlp_result = process_news(
                text,
                target_language=target_lang,
                topic=None if topic == "auto" else topic,
                translate_stage=translate_stage,
                source_url=source_url,
            )
        except Exception as exc:
            flash(f"An error occurred while processing the article: {exc}", "danger")
            return redirect(url_for("index"))

        lang_display = SUPPORTED_LANGUAGES.get(nlp_result["target_language"], (target_lang.upper(),))[0]
        src_lang_display = SUPPORTED_LANGUAGES.get(nlp_result["source_language"], (nlp_result["source_language"].upper(),))[0]

        return render_template(
            "result.html",
            original=text,
            article_title=article_title,
            source_url=source_url,
            detected_topic=nlp_result["detected_topic"],
            source_lang=nlp_result["source_language"],
            source_lang_display=src_lang_display,
            target_lang=nlp_result["target_language"],
            target_lang_display=lang_display,
            translate_stage=nlp_result["translate_stage"],
            translation_status=nlp_result["translation_status"],
            summary=nlp_result["english_summary"],
            short_summary=nlp_result["short_summary"],
            translated=nlp_result["translated"],
            translated_summary=nlp_result["translated_summary"],
            keywords=nlp_result["keywords"],
            ai_detection=nlp_result["ai_detection"],
            plagiarism=nlp_result["plagiarism"],
            stats=nlp_result["stats"],
        )

    return render_template(
        "index.html",
        languages=SUPPORTED_LANGUAGES,
        topics=TOPICS,
    )


@app.route("/about", methods=["GET"])
def about():
    return render_template("about.html", languages=SUPPORTED_LANGUAGES, topics=TOPICS)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/process", methods=["POST"])
def process():
    """JSON / form API endpoint for programmatic article processing."""
    data = request.get_json(silent=True) or request.form or {}
    url = str(data.get("url", "") or "").strip()
    text = str(data.get("text", "") or "").strip()
    target_lang = str(data.get("target_lang", "fr") or "fr").strip().lower()
    topic = str(data.get("topic", "auto") or "auto").strip().lower()
    translate_stage = str(data.get("translate_stage", "after") or "after").strip().lower()

    article_title = None
    source_url = None

    if url:
        normalized_url, norm_err = normalize_url(url)
        if norm_err:
            return jsonify({"status": "error", "error": norm_err}), 400
        fetched_text, fetch_error, article_title = fetch_article_from_url(normalized_url)
        if fetch_error:
            return jsonify({"status": "error", "error": fetch_error}), 400
        text = fetched_text
        source_url = normalized_url
    elif not text:
        return jsonify({"status": "error", "error": "Provide 'text' or 'url' in the request payload."}), 400

    try:
        result = process_news(
            text,
            target_language=target_lang,
            topic=None if topic == "auto" else topic,
            translate_stage=translate_stage,
            source_url=source_url,
        )
    except Exception as exc:
        return jsonify({"status": "error", "error": f"Processing failed: {exc}"}), 500
    return jsonify({"status": "ok", "article_title": article_title, **result})


@app.errorhandler(413)
def file_too_large(_error):
    if request.path.startswith("/process"):
        return jsonify({"status": "error", "error": "Uploaded file exceeds 5 MB limit."}), 413
    flash("Uploaded file is too large (maximum allowed size is 5 MB).", "danger")
    return redirect(url_for("index"))


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/process"):
        return jsonify({"status": "error", "error": "Endpoint not found."}), 404
    flash("The requested page was not found. Redirected to Home.", "warning")
    return redirect(url_for("index"))


@app.errorhandler(500)
def internal_error(error):
    if request.path.startswith("/process"):
        return jsonify({"status": "error", "error": f"Internal server error: {error}"}), 500
    flash("An unexpected error occurred. Please try again.", "danger")
    return redirect(url_for("index"))


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug, threaded=True)
