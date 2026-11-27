import requests
from flask import Flask, request, jsonify, Response
import json
import unicodedata

app = Flask(__name__)

# --- CONFIG ---
AUTH_HEADERS = {
    'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/87.0.4280.88 Safari/537.36",
    'Accept-Encoding': "gzip",
    'e-auth-v': "e1",
    'e-auth': "902e6117-ef15-4ec8-ac5e-56ff82cf2020",
    'e-auth-c': "42",
    'e-auth-k': "PgdtSBeR0MumR7fO"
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
    "019": "Banglalink",
}

BD_PREFIXES = ("013", "014", "015", "016", "017", "018", "019")

# In-memory cache: cli -> (content_bytes, content_type)
PIC_CACHE = {}


def format_bd_number(num: str):
    num = num.strip().replace(" ", "").replace("-", "")
    if num.startswith("+88"):
        num = num[3:]
    elif num.startswith("88") and len(num) > 11:
        num = num[2:]

    if len(num) == 11 and num.startswith(BD_PREFIXES):
        prefix = num[:3]
        operator = BD_OPERATORS.get(prefix, "Unknown")
        return num, operator
    return None, None


def fix_bangla_text(text: str) -> str:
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


def fetch_picture(api_cli: str):
    """Fetch raw picture bytes from Eyecon."""
    pic_params = {
        'cli': api_cli,
        'is_callerid': "true",
        'size': "big",
        'type': "0",
        'src': "MenifaFragment",
        'cancelfresh': "0",
        'cv': CV
    }
    pic_headers = dict(AUTH_HEADERS)
    pic_headers.update({
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/87.0.4280.88 Safari/537.36",
    })

    try:
        r = requests.get(PIC_URL, params=pic_params, headers=pic_headers, timeout=15)
        content_type = r.headers.get("Content-Type", "image/jpeg")

        if "image" in content_type and r.content:
            return r.content, content_type

        # Sometimes it returns JSON with a signed URL
        try:
            j = r.json()
            img_url = None
            if isinstance(j, dict):
                img_url = j.get("url") or j.get("pic") or j.get("image")
            elif isinstance(j, list) and j and isinstance(j[0], dict):
                img_url = j[0].get("url")

            if img_url:
                r2 = requests.get(img_url, headers=pic_headers, timeout=15)
                if r2.content:
                    return r2.content, r2.headers.get("Content-Type", "image/jpeg")
        except Exception:
            pass

    except Exception:
        pass

    return None, None


@app.route("/find", methods=["GET"])
def find():
    raw = request.args.get("num", "").strip()
    if not raw:
        return jsonify({"error": "Missing 'num' parameter"}), 400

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
                "message": "This number is not a Bangladeshi number. Please provide the full number with country code (e.g., 8801XXXXXXXXX)."
            }), 400
        full_num = cleaned
        api_cli = cleaned
        country = "Unknown"
        country_code = "+" + cleaned[:2]
        operator = "Unknown"
        bd_num = cleaned

    # --- Get name ---
    name_params = {
        'cli': api_cli,
        'lang': "bn,en",
        'is_callerid': "true",
        'is_ic': "true",
        'cv': CV,
        'requestApi': "okHttp",
        'source': "MenifaFragment"
    }
    name_headers = dict(AUTH_HEADERS)
    name_headers.update({
        'Accept': "application/json",
        'accept-charset': "UTF-8",
        'content-type': "application/x-www-form-urlencoded; charset=utf-8",
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    })

    name_result = {}
    try:
        r = requests.get(NAME_URL, params=name_params, headers=name_headers, timeout=15)
        data = r.json()
        if isinstance(data, list) and data:
            name_result = data[0]
    except Exception as e:
        name_result = {"error": str(e)}

    display_name = fix_bangla_text(name_result.get("name", "Unknown"))
    suspicious = name_result.get("suspicious_spam", False)

    # --- Fetch picture and cache it, then expose via /pic/<cli> ---
    pic_content, pic_content_type = fetch_picture(api_cli)
    picture_link = None
    if pic_content:
        PIC_CACHE[api_cli] = (pic_content, pic_content_type)

        # Build public URL using the request host
        host = request.host_url.rstrip("/")
        picture_link = f"{host}/pic/{api_cli}"

    wa_text = "I Get your number from a telegram bot which is make by Bangladesh Cyber Zone"
    whatsapp = f"https://wa.me/{full_num}?text={wa_text.replace(' ', '%20')}"
    telegram = f"https://t.me/+{full_num}"

    response = {
        "number": bd_num if bd_num else cleaned,
        "formated number": full_num,
        "country": country,
        "operator": operator,
        "Country code": country_code,
        "name": display_name,
        "suspicious_spam": suspicious,
        "whatsapp": whatsapp,
        "telegram": telegram,
        "picture": picture_link,    
        "": ""
    }

    return app.response_class(
        response=json.dumps(response, ensure_ascii=False, indent=2),
        status=200,
        mimetype="application/json; charset=utf-8"
    )


@app.route("/pic/<cli>", methods=["GET"])
def serve_pic(cli):
    """Serve cached picture. If not cached, fetch it now."""
    if cli in PIC_CACHE:
        content, ctype = PIC_CACHE[cli]
        return Response(content, mimetype=ctype)

    content, ctype = fetch_picture(cli)
    if not content:
        return "Picture not found", 404

    PIC_CACHE[cli] = (content, ctype)
    return Response(content, mimetype=ctype)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
    