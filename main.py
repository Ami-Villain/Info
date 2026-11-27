
import requests
from flask import Flask, request, jsonify, Response
import json
import unicodedata
from urllib.parse import quote

app = Flask(__name__)

# CONFIG
AUTH_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept-Encoding": "gzip",
    "e-auth-v": "e1",
    "e-auth": "902e6117-ef15-4ec8-ac5e-56ff82cf2020",
    "e-auth-c": "42",
    "e-auth-k": "PgdtSBeR0MumR7fO"
}

PIC_URL = "https://api.eyecon-app.com/app/pic"
NAME_URL = "https://api.eyecon-app.com/app/getnames.jsp"

CV = "vc_786_vn_4.2026.09.06.1153_a"

BD_OPERATORS = {
    "013": "Grameenphone",
    "014": "Banglalink",
    "015": "Teletalk",
    "016": "Airtel",
    "017": "Grameenphone",
    "018": "Robi",
    "019": "Banglalink"
}

BD_PREFIXES = tuple(BD_OPERATORS.keys())


def format_bd_number(num):
    num = num.strip().replace(" ", "").replace("-", "")

    if num.startswith("+88"):
        num = num[3:]
    elif num.startswith("88") and len(num) > 11:
        num = num[2:]

    if len(num) == 11 and num.startswith(BD_PREFIXES):
        return num, BD_OPERATORS.get(num[:3], "Unknown")

    return None, None


def fix_bangla_text(text):
    if not text:
        return text

    try:
        if "\\u" in text:
            text = text.encode("utf-8").decode("unicode_escape")
    except Exception:
        pass

    text = unicodedata.normalize("NFC", text)

    for ch in ["\u200b", "\u200c", "\u200d", "\ufeff"]:
        text = text.replace(ch, "")

    return text.strip()


def fetch_picture(api_cli):
    params = {
        "cli": api_cli,
        "is_callerid": "true",
        "size": "big",
        "type": "0",
        "src": "MenifaFragment",
        "cancelfresh": "0",
        "cv": CV
    }

    try:
        r = requests.get(
            PIC_URL,
            params=params,
            headers=AUTH_HEADERS,
            timeout=12
        )

        if not r.ok:
            return None, None

        content_type = r.headers.get("Content-Type", "")

        if "image/" in content_type and r.content:
            return r.content, content_type

        try:
            data = r.json()

            img_url = None

            if isinstance(data, dict):
                img_url = (
                    data.get("url")
                    or data.get("pic")
                    or data.get("image")
                )

            elif isinstance(data, list) and data:
                img_url = data[0].get("url")

            if img_url:
                img = requests.get(
                    img_url,
                    timeout=12
                )

                if img.ok and img.headers.get(
                    "Content-Type", ""
                ).startswith("image/"):
                    return img.content, img.headers.get(
                        "Content-Type"
                    )

        except Exception:
            pass

    except requests.RequestException:
        pass

    return None, None


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "status": "online",
        "api": "Recruitment API",
        "usage": "/find?num=017XXXXXXXX",
        "developer": "Ami Villain"
    })


@app.route("/find", methods=["GET"])
def find():

    raw = request.args.get("num", "").strip()

    if not raw:
        return jsonify({
            "error": "Missing num parameter"
        }), 400

    cleaned = raw.replace(" ", "").replace("-", "").replace("+", "")

    bd_num, operator = format_bd_number(cleaned)

    if bd_num:
        country = "Bangladesh 🇧🇩"
        country_code = "+880"
        full_num = "88" + bd_num
        api_cli = full_num

    else:
        if not cleaned.startswith("88") or len(cleaned) < 12:
            return jsonify({
                "error": "Country code required",
                "message": "Use full number with country code."
            }), 400

        full_num = cleaned
        api_cli = cleaned
        country = "Unknown"
        country_code = "+" + cleaned[:2]
        operator = "Unknown"
        bd_num = cleaned

    name_params = {
        "cli": api_cli,
        "lang": "bn,en",
        "is_callerid": "true",
        "is_ic": "true",
        "cv": CV,
        "requestApi": "okHttp",
        "source": "MenifaFragment"
    }

    name_headers = dict(AUTH_HEADERS)

    name_headers.update({
        "Accept": "application/json",
        "accept-charset": "UTF-8",
        "content-type": "application/x-www-form-urlencoded; charset=utf-8",
        "User-Agent": "Mozilla/5.0"
    })

    name_result = {}

    try:
        r = requests.get(
            NAME_URL,
            params=name_params,
            headers=name_headers,
            timeout=12
        )

        r.raise_for_status()
        data = r.json()

        if isinstance(data, list) and data:
            name_result = data[0]

    except (requests.RequestException, ValueError):
        name_result = {}

    display_name = fix_bangla_text(
        name_result.get("name", "Unknown")
    )

    suspicious = name_result.get(
        "suspicious_spam", False
    )

    whatsapp_text = (
        "I Get your number from a telegram bot "
        "which is make by Bangladesh Cyber Zone"
    )

    whatsapp = (
        f"https://wa.me/{full_num}"
        f"?text={quote(whatsapp_text)}"
    )

    telegram = f"https://t.me/+{full_num}"

    response = {
        "number": bd_num,
        "formated number": full_num,
        "country": country,
        "operator": operator,
        "Country code": country_code,
        "name": display_name,
        "suspicious_spam": suspicious,
        "whatsapp": whatsapp,
        "telegram": telegram,
        "picture": f"{request.host_url.rstrip('/')}/pic/{api_cli}"
    }

    return app.response_class(
        response=json.dumps(
            response,
            ensure_ascii=False,
            indent=2
        ),
        status=200,
        mimetype="application/json"
    )


@app.route("/pic/<cli>", methods=["GET"])
def serve_pic(cli):

    if not cli.isdigit() or not (10 <= len(cli) <= 15):
        return jsonify({"error": "Invalid number"}), 400

    content, content_type = fetch_picture(cli)

    if not content:
        return jsonify({
            "error": "Picture not found"
        }), 404

    return Response(
        content,
        mimetype=content_type,
        headers={
            "Cache-Control": "public, max-age=3600"
        }
    )
    