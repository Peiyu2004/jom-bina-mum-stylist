import base64
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from io import BytesIO

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, session
from flask_cors import CORS
from openai import OpenAI, OpenAIError
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash

from image_helper import create_background_cutout, process_and_save_image

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("WARDROBE_DATA_DIR", os.path.join(BASE_DIR, "data"))
UPLOAD_DIR = os.getenv("WARDROBE_UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))
CUTOUT_DIR = os.path.join(DATA_DIR, "cutouts")
CUTOUTS_ENABLED = os.getenv("ENABLE_CUTOUTS", "true").lower() == "true"
DB_PATH = os.path.join(DATA_DIR, "wardrobe.sqlite3")
MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_CATEGORIES = {"Clothing", "Hijab", "Shoes", "Bag", "Hat", "Bracelet"}
ALLOWED_OCCASIONS = {"Casual errands", "Kenduri", "Office", "Raya"}
ALLOWED_FORMALITY = {"Casual", "Smart casual", "Formal"}
ALLOWED_TARGET_ITEMS = {
    "Top", "Bottoms", "Dress / kurung", "Hijab / shawl",
    "Shoes", "Bag", "Hat", "Bracelet", "Other",
}
MATCH_SCORE_WEIGHTS = {
    "color_harmony": 25,
    "occasion_formality": 20,
    "item_role_fit": 20,
    "wardrobe_accessory_coordination": 25,
    "pattern_style_cohesion": 10,
}
DEMO_ACCOUNT_ENABLED = os.getenv("ENABLE_DEMO_ACCOUNT", "true").lower() == "true"
DEMO_EMAIL = "demo@mumstylist.local"
DEMO_PASSWORD = "MumStylistDemo2026!"

app = Flask(__name__)
MAX_MATCH_IMAGES = 4
app.config.update(
    MAX_CONTENT_LENGTH=MAX_IMAGE_BYTES * MAX_MATCH_IMAGES + 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(days=14),
    SECRET_KEY=os.getenv("SECRET_KEY") or "local-development-only-change-before-deploy",
)
CORS(app, supports_credentials=True, origins=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"))


def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS wardrobe (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            color TEXT NOT NULL,
            pattern TEXT NOT NULL,
            occasion TEXT NOT NULL,
            formality TEXT NOT NULL,
            image_filename TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            shopping_filename TEXT NOT NULL,
            shopping_filenames TEXT NOT NULL DEFAULT '[]',
            shopping_categories TEXT NOT NULL DEFAULT '[]',
            score INTEGER NOT NULL,
            score_breakdown TEXT NOT NULL DEFAULT '{}',
            target_item TEXT NOT NULL DEFAULT 'Other',
            explanation TEXT NOT NULL,
            pairings TEXT NOT NULL,
            clashes TEXT NOT NULL,
            missing_pieces TEXT NOT NULL,
            is_liked INTEGER NOT NULL DEFAULT 0,
            is_saved INTEGER NOT NULL DEFAULT 0,
            mannequin_layout TEXT NOT NULL DEFAULT '{}',
            wardrobe_item_ids TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        );
        """
    )
    match_columns = {row["name"] for row in conn.execute("PRAGMA table_info(matches)")}
    if "score_breakdown" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN score_breakdown TEXT NOT NULL DEFAULT '{}'")
    if "target_item" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN target_item TEXT NOT NULL DEFAULT 'Other'")
    if "shopping_filenames" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN shopping_filenames TEXT NOT NULL DEFAULT '[]'")
    if "shopping_categories" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN shopping_categories TEXT NOT NULL DEFAULT '[]'")
    if "mannequin_layout" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN mannequin_layout TEXT NOT NULL DEFAULT '{}'")
    if "wardrobe_item_ids" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN wardrobe_item_ids TEXT NOT NULL DEFAULT '[]'")
    return conn


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def serialize_wardrobe(row):
    item = dict(row)
    filename = item.pop("image_filename")
    item["image_url"] = f"/uploads/{filename}"
    item["cutout_image_url"] = f"/uploads/{filename}?cutout=1"
    return item


def serialize_match(row):
    match = dict(row)
    filename = match.pop("shopping_filename")
    filenames = json.loads(match.pop("shopping_filenames", "[]"))
    categories = json.loads(match.pop("shopping_categories", "[]"))
    if not filenames:
        filenames = [filename]
    if len(categories) != len(filenames):
        categories = [match.get("target_item", "Other")] + ["Other"] * (len(filenames) - 1)
    match["shopping_image_url"] = f"/uploads/{filename}"
    match["cutout_image_url"] = f"/uploads/{filename}?cutout=1"
    match["shopping_items"] = [
        {
            "image_url": f"/uploads/{item_filename}",
            "cutout_image_url": f"/uploads/{item_filename}?cutout=1",
            "target_item": categories[index],
        }
        for index, item_filename in enumerate(filenames)
    ]
    for field in ("score_breakdown", "pairings", "clashes", "missing_pieces", "mannequin_layout", "wardrobe_item_ids"):
        match[field] = json.loads(match[field])
    match["is_liked"] = bool(match["is_liked"])
    match["is_saved"] = bool(match["is_saved"])
    return match


def paired_wardrobe_items(conn, user_id, pairings, allowed_ids=None):
    pairing_by_id = {}
    for pairing in pairings:
        match = re.search(r"\b(?:wardrobe\s*)?id\s*[:#]?\s*(\d+)\b", pairing, re.IGNORECASE)
        if match:
            item_id = int(match.group(1))
            if allowed_ids is None or item_id in allowed_ids:
                pairing_by_id[item_id] = pairing
    if not pairing_by_id:
        return []

    placeholders = ",".join("?" for _ in pairing_by_id)
    rows = conn.execute(
        f"SELECT * FROM wardrobe WHERE user_id = ? AND id IN ({placeholders})",
        (user_id, *pairing_by_id.keys()),
    ).fetchall()
    items = []
    for row in rows:
        item = serialize_wardrobe(row)
        item["reason"] = pairing_by_id[item["id"]]
        items.append(item)
    return items


def selected_wardrobe_items(conn, user_id, selected_ids):
    if not selected_ids:
        return []
    placeholders = ",".join("?" for _ in selected_ids)
    rows = conn.execute(
        f"SELECT * FROM wardrobe WHERE user_id = ? AND id IN ({placeholders})",
        (user_id, *selected_ids),
    ).fetchall()
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(selected_ids):
        return None
    return [by_id[item_id] for item_id in selected_ids]


def wardrobe_exists(conn, user_id):
    return conn.execute(
        "SELECT 1 FROM wardrobe WHERE user_id = ? LIMIT 1", (user_id,)
    ).fetchone() is not None


def login_required(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Please sign in to continue."}), 401
        return handler(*args, **kwargs)

    return wrapped


def valid_image(file_storage):
    if not file_storage or not file_storage.filename:
        return False
    file_storage.stream.seek(0)
    raw_image = file_storage.stream.read(MAX_IMAGE_BYTES + 1)
    file_storage.stream.seek(0)
    if not raw_image or len(raw_image) > MAX_IMAGE_BYTES:
        return False
    try:
        with Image.open(BytesIO(raw_image)) as image:
            if image.width * image.height > 25_000_000:
                return False
            image.verify()
        return True
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return False


def image_data_url(filename):
    path = os.path.join(UPLOAD_DIR, filename)
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=78, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def get_ai_client():
    api_key = os.getenv("ILMU_API_KEY")
    if not api_key:
        return None
    return OpenAI(
        api_key=api_key,
        base_url=os.getenv("ILMU_BASE_URL", "https://api.ilmu.ai/v1"),
        default_headers={"X-ILMU-No-Capture": "true"},
        timeout=45,
        max_retries=1,
    )


def normalize_ai_result(content):
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    try:
        result = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("The stylist returned an unreadable result. Please try again.") from error
    if not isinstance(result, dict):
        raise ValueError("The stylist returned an incomplete result. Please try again.")
    score_breakdown = result.get("score_breakdown")
    explanation = result.get("explanation")
    pairings = result.get("pairings", [])
    clashes = result.get("clashes", [])
    missing_pieces = result.get("missing_pieces", [])
    if (
        not isinstance(score_breakdown, dict)
        or any(
            isinstance(score_breakdown.get(key), bool)
            or not isinstance(score_breakdown.get(key), (int, float))
            or not 0 <= score_breakdown[key] <= 100
            for key in MATCH_SCORE_WEIGHTS
        )
        or not isinstance(explanation, str)
        or not explanation.strip()
        or not all(isinstance(value, list) for value in (pairings, clashes, missing_pieces))
        or not all(isinstance(value, str) for value in pairings + clashes + missing_pieces)
    ):
        raise ValueError("The stylist returned an incomplete result. Please try again.")
    normalized_breakdown = {key: round(score_breakdown[key]) for key in MATCH_SCORE_WEIGHTS}
    weighted_score = round(
        sum(normalized_breakdown[key] * weight for key, weight in MATCH_SCORE_WEIGHTS.items()) / 100
    )
    return {
        "score": weighted_score,
        "score_breakdown": normalized_breakdown,
        "explanation": explanation.strip(),
        "pairings": pairings[:8],
        "clashes": clashes[:8],
        "missing_pieces": missing_pieces[:8],
    }


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.get("/")
def home():
    return "Connected to server"


@app.post("/api/auth/register")
def register():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip().lower()
    password = payload.get("password", "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"error": "Enter a valid email address."}), 400
    if not isinstance(password, str) or len(password) < 8:
        return jsonify({"error": "Use a password with at least 8 characters."}), 400
    if DEMO_ACCOUNT_ENABLED and email == DEMO_EMAIL:
        return jsonify({"error": "That email address is reserved for the shared demo account."}), 409

    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (email, generate_password_hash(password), now_iso()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with that email already exists."}), 409
    finally:
        conn.close()
    session.clear()
    session["user_id"] = cursor.lastrowid
    session["email"] = email
    session.permanent = True
    return jsonify({"user": {"email": email}}), 201


@app.post("/api/auth/login")
def login():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip().lower()
    password = payload.get("password", "")
    if email == DEMO_EMAIL and not DEMO_ACCOUNT_ENABLED:
        return jsonify({"error": "The shared demo account is disabled in this environment."}), 403

    conn = get_db()
    user = conn.execute("SELECT id, email, password_hash FROM users WHERE email = ?", (email,)).fetchone()
    if email == DEMO_EMAIL and isinstance(password, str) and password == DEMO_PASSWORD:
        if not user:
            conn.execute(
                "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
                (DEMO_EMAIL, generate_password_hash(DEMO_PASSWORD), now_iso()),
            )
        elif not check_password_hash(user["password_hash"], DEMO_PASSWORD):
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(DEMO_PASSWORD), user["id"]),
            )
        conn.commit()
        user = conn.execute("SELECT id, email, password_hash FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if not user or not isinstance(password, str) or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Email or password is incorrect."}), 401
    session.clear()
    session["user_id"] = user["id"]
    session["email"] = user["email"]
    session.permanent = True
    return jsonify({"user": {"email": user["email"]}})


@app.get("/api/auth/me")
def current_user():
    if not session.get("user_id"):
        return jsonify({"user": None})
    return jsonify({"user": {"email": session.get("email")}})


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/wardrobe")
@login_required
def list_wardrobe():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM wardrobe WHERE user_id = ? ORDER BY id DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return jsonify([serialize_wardrobe(row) for row in rows])


@app.post("/api/wardrobe")
@login_required
def create_wardrobe_item():
    image = request.files.get("image")
    if not valid_image(image):
        return jsonify({"error": "Choose a valid image under 8 MB."}), 400

    name = request.form.get("name", "").strip()
    category = request.form.get("category", "")
    color = request.form.get("color", "").strip()
    pattern = request.form.get("pattern", "").strip()
    occasion = request.form.get("occasion", "")
    formality = request.form.get("formality", "")
    if not name or len(name) > 80 or not color or len(color) > 50:
        return jsonify({"error": "Add an item name and color (each within the allowed length)."}), 400
    if category not in ALLOWED_CATEGORIES or occasion not in ALLOWED_OCCASIONS or formality not in ALLOWED_FORMALITY:
        return jsonify({"error": "Choose a valid category, occasion, and formality."}), 400
    if len(pattern) > 50:
        return jsonify({"error": "Keep the pattern description under 50 characters."}), 400

    filename, _ = process_and_save_image(image, UPLOAD_DIR)
    conn = get_db()
    cursor = conn.execute(
        """INSERT INTO wardrobe
        (user_id, name, category, color, pattern, occasion, formality, image_filename, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (session["user_id"], name, category, color, pattern, occasion, formality, filename, now_iso()),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM wardrobe WHERE id = ?", (cursor.lastrowid,)).fetchone()
    conn.close()
    return jsonify(serialize_wardrobe(row)), 201


@app.delete("/api/wardrobe/<int:item_id>")
@login_required
def delete_wardrobe_item(item_id):
    conn = get_db()
    row = conn.execute(
        "SELECT image_filename FROM wardrobe WHERE id = ? AND user_id = ?",
        (item_id, session["user_id"]),
    ).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Wardrobe item not found."}), 404
    conn.execute("DELETE FROM wardrobe WHERE id = ? AND user_id = ?", (item_id, session["user_id"]))
    conn.commit()
    conn.close()
    image_path = os.path.join(UPLOAD_DIR, row["image_filename"])
    if os.path.isfile(image_path):
        os.remove(image_path)
    cutout_path = os.path.join(CUTOUT_DIR, f"{os.path.splitext(row['image_filename'])[0]}.png")
    if os.path.isfile(cutout_path):
        os.remove(cutout_path)
    return jsonify({"ok": True})


@app.post("/api/matches/analyze")
@login_required
def analyze_match():
    shopping_images = request.files.getlist("shopping_images")
    if not shopping_images:
        legacy_image = request.files.get("screenshot")
        shopping_images = [legacy_image] if legacy_image else []
    if not shopping_images or len(shopping_images) > MAX_MATCH_IMAGES:
        return jsonify({"error": f"Choose between 1 and {MAX_MATCH_IMAGES} shopping images."}), 400
    if any(not valid_image(image) for image in shopping_images):
        return jsonify({"error": "Choose valid shopping images under 8 MB each."}), 400

    occasion = request.form.get("occasion", "")
    try:
        categories = json.loads(request.form.get("shopping_categories", "[]"))
    except (TypeError, ValueError):
        return jsonify({"error": "Shopping item categories must be a valid list."}), 400
    if not categories:
        categories = [request.form.get("target_item", "Other")] + ["Other"] * (len(shopping_images) - 1)
    if (
        not isinstance(categories, list)
        or len(categories) != len(shopping_images)
        or any(category not in ALLOWED_TARGET_ITEMS for category in categories)
    ):
        return jsonify({"error": "Choose a valid category for every shopping image."}), 400

    target_item = categories[0]
    notes = request.form.get("notes", "").strip()[:300]
    try:
        selected_ids = json.loads(request.form.get("wardrobe_item_ids", "[]"))
    except (TypeError, ValueError):
        return jsonify({"error": "Selected wardrobe items must be a valid list."}), 400
    if (
        not isinstance(selected_ids, list)
        or len(selected_ids) > 10
        or any(type(item_id) is not int or item_id < 1 for item_id in selected_ids)
        or len(set(selected_ids)) != len(selected_ids)
    ):
        return jsonify({"error": "Select up to 10 distinct wardrobe items."}), 400
    if occasion not in ALLOWED_OCCASIONS:
        return jsonify({"error": "Choose a valid occasion."}), 400

    conn = get_db()
    if selected_ids:
        wardrobe = selected_wardrobe_items(conn, session["user_id"], selected_ids)
        if wardrobe is None:
            conn.close()
            return jsonify({"error": "One or more selected wardrobe items are unavailable."}), 400
    else:
        wardrobe = []
    if not wardrobe and not wardrobe_exists(conn, session["user_id"]):
        conn.close()
        return jsonify({"error": "Add at least one wardrobe item before creating a match."}), 400

    client = get_ai_client()
    if client is None:
        conn.close()
        return jsonify({
            "error": "AI matching is not configured yet. Add your ILMU API key to server/.env, then restart the backend."
        }), 503

    wardrobe_context = "\n".join(
        f"ID {item['id']}: {item['name']} — {item['category']}, {item['color']}, "
        f"{item['pattern'] or 'plain'}, {item['formality']}, for {item['occasion']}."
        for item in wardrobe
    )
    shopping_filenames = []
    for shopping_image in shopping_images:
        filename, _ = process_and_save_image(shopping_image, UPLOAD_DIR)
        shopping_filenames.append(filename)
    shopping_filename = shopping_filenames[0]
    shopping_context = "\n".join(
        f"Shopping image {index + 1} is the {category} being considered."
        for index, category in enumerate(categories)
    )
    outfit_set_prompt = (
        "Treat all shopping images as separate pieces of one intended outfit and assess how they work together. "
        "Identify any clashes between the shopping pieces as well as with the selected owned items. "
        if len(shopping_images) > 1
        else f"Focus on the target item category: {target_item}. "
    )
    selected_prompt = (
        "The user explicitly selected the following wardrobe items for assessment. Include every selected item "
        "as a pairing and clearly mention any clash rather than assuming it coordinates: "
    )
    content = [
        {
            "type": "text",
            "text": (
                f"{shopping_context}\n{outfit_set_prompt}"
                "For each shopping image, focus on its labeled item category. Ignore the background and model's body, "
                "and do not mistake other garments or accessories in a photo for the labeled item. "
                "The images following the shopping photos are owned wardrobe items; assess those as pairings. "
                f"{selected_prompt}"
                "Consider hats, bracelets, shoes, and bags as optional accessories that can complete the look "
                "when they genuinely suit the item and occasion; never invent accessories the user does not own. "
                "Rate each factor from 0 to 100 and return them under score_breakdown with exactly these keys: "
                "color_harmony, occasion_formality, item_role_fit, wardrobe_accessory_coordination, "
                "pattern_style_cohesion. "
                "The app calculates the final score using weights: colour harmony 25%, occasion/formality fit 20%, "
                "item role/category suitability 20%, coordination with the owned wardrobe and relevant accessories "
                "25%, and pattern/style cohesion 10%. "
                "For wardrobe_accessory_coordination, consider owned clothes, hijabs, shoes, bags, hats, and bracelets; "
                "do not penalize the user when an accessory is not needed or not in their wardrobe. "
                "Return only valid JSON with score_breakdown, explanation (friendly English), pairings "
                "(array of strings, each beginning with the exact wardrobe ID like 'ID 123: reason'), "
                "clashes (array of strings), and missing_pieces (array of strings). "
                "Only pair an item if its wardrobe ID is present in the supplied details. "
                "If the target item is obscured or cannot be identified, say so in the explanation, lower the score, "
                "and do not guess. Do not make claims about body fit or measurements. "
                f"\nOccasion: {occasion}\nUser note: {notes or 'None'}\nWardrobe details:\n{wardrobe_context}"
            ),
        },
    ]
    try:
        for filename in shopping_filenames:
            content.append({"type": "image_url", "image_url": {"url": image_data_url(filename)}})
        for item in wardrobe:
            content.append({"type": "image_url", "image_url": {"url": image_data_url(item["image_filename"])}})
        response = client.chat.completions.create(
            model=os.getenv("ILMU_VISION_MODEL", "ilmu-vision-v1.3"),
            messages=[
                {
                    "role": "system",
                    "content": "You are a practical, kind Malaysian personal stylist. Compare shopping items with the user's wardrobe. Output only JSON.",
                },
                {"role": "user", "content": content},
            ],
        )
        result = normalize_ai_result(response.choices[0].message.content)
    except OpenAIError:
        for filename in shopping_filenames:
            os.remove(os.path.join(UPLOAD_DIR, filename))
        conn.close()
        return jsonify({"error": "The AI stylist could not analyze this image right now. Check the ILMU configuration and try again."}), 502
    except (OSError, UnidentifiedImageError, ValueError):
        for filename in shopping_filenames:
            image_path = os.path.join(UPLOAD_DIR, filename)
            if os.path.isfile(image_path):
                os.remove(image_path)
        conn.close()
        return jsonify({"error": "The image or AI response could not be processed. Please try another photo."}), 422

    if selected_ids:
        already_paired = {
            int(match.group(1))
            for pairing in result["pairings"]
            if (match := re.search(r"\b(?:wardrobe\s*)?id\s*[:#]?\s*(\d+)\b", pairing, re.IGNORECASE))
        }
        for item in wardrobe:
            if item["id"] not in already_paired:
                result["pairings"].append(
                    f"ID {item['id']}: Selected for this outfit check — review the clash notes for compatibility."
                )

    cursor = conn.execute(
        """INSERT INTO matches
        (user_id, shopping_filename, shopping_filenames, shopping_categories, score, score_breakdown,
         target_item, explanation, pairings, clashes, missing_pieces, wardrobe_item_ids, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            session["user_id"],
            shopping_filename,
            json.dumps(shopping_filenames),
            json.dumps(categories),
            result["score"],
            json.dumps(result["score_breakdown"]),
            target_item,
            result["explanation"],
            json.dumps(result["pairings"]),
            json.dumps(result["clashes"]),
            json.dumps(result["missing_pieces"]),
            json.dumps(selected_ids),
            now_iso(),
        ),
    )
    conn.commit()
    result["id"] = cursor.lastrowid
    result["shopping_image_url"] = f"/uploads/{shopping_filename}"
    result["cutout_image_url"] = f"/uploads/{shopping_filename}?cutout=1"
    result["shopping_items"] = [
        {
            "image_url": f"/uploads/{filename}",
            "cutout_image_url": f"/uploads/{filename}?cutout=1",
            "target_item": categories[index],
        }
        for index, filename in enumerate(shopping_filenames)
    ]
    result["target_item"] = target_item
    result["wardrobe_items"] = paired_wardrobe_items(
        conn, session["user_id"], result["pairings"], allowed_ids=set(selected_ids)
    )
    result["is_liked"] = False
    result["is_saved"] = False
    conn.close()
    return jsonify(result)


@app.get("/api/matches")
@login_required
def list_saved_matches():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM matches WHERE user_id = ? AND (is_saved = 1 OR is_liked = 1) ORDER BY id DESC",
        (session["user_id"],),
    ).fetchall()
    matches = []
    for row in rows:
        match = serialize_match(row)
        match["wardrobe_items"] = paired_wardrobe_items(
            conn, row["user_id"], match["pairings"], allowed_ids=set(match["wardrobe_item_ids"])
        )
        matches.append(match)
    conn.close()
    return jsonify(matches)


@app.patch("/api/matches/<int:match_id>")
@login_required
def update_match(match_id):
    payload = request.get_json(silent=True) or {}
    updates = {}
    for key in ("is_liked", "is_saved"):
        if key in payload and isinstance(payload[key], bool):
            updates[key] = int(payload[key])
    layout = payload.get("mannequin_layout")
    if layout is not None:
        if not isinstance(layout, dict):
            return jsonify({"error": "The mannequin layout must be an object."}), 400
        for entry in layout.values():
            if not isinstance(entry, dict) or not isinstance(entry.get("x"), (int, float)) \
                    or not isinstance(entry.get("y"), (int, float)) \
                    or not isinstance(entry.get("scale"), (int, float)) \
                    or not (0.2 <= entry["scale"] <= 4 and 0 <= entry["x"] <= 400 and 0 <= entry["y"] <= 500):
                return jsonify({"error": "The mannequin layout contains invalid values."}), 400
        updates["mannequin_layout"] = json.dumps(layout)
    if not updates:
        return jsonify({"error": "Set a valid liked or saved state."}), 400

    conn = get_db()
    row = conn.execute(
        "SELECT id FROM matches WHERE id = ? AND user_id = ?",
        (match_id, session["user_id"]),
    ).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Match not found."}), 404
    assignments = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(
        f"UPDATE matches SET {assignments} WHERE id = ? AND user_id = ?",
        (*updates.values(), match_id, session["user_id"]),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.get("/uploads/<path:filename>")
@login_required
def serve_upload(filename):
    conn = get_db()
    owned_wardrobe_image = conn.execute(
        "SELECT 1 FROM wardrobe WHERE image_filename = ? AND user_id = ?",
        (filename, session["user_id"]),
    ).fetchone()
    owned_match_image = conn.execute(
        "SELECT 1 FROM matches WHERE shopping_filename = ? AND user_id = ?",
        (filename, session["user_id"]),
    ).fetchone()
    if not owned_match_image:
        match_rows = conn.execute(
            "SELECT shopping_filenames FROM matches WHERE user_id = ?",
            (session["user_id"],),
        ).fetchall()
        owned_match_image = any(
            filename in json.loads(row["shopping_filenames"] or "[]")
            for row in match_rows
        )
    conn.close()
    if not owned_wardrobe_image and not owned_match_image:
        return jsonify({"error": "Image not found."}), 404
    if request.args.get("cutout") == "1":
        if not CUTOUTS_ENABLED:
            return send_from_directory(UPLOAD_DIR, filename)
        cutout_filename = f"{os.path.splitext(filename)[0]}.png"
        cutout_path = os.path.join(CUTOUT_DIR, cutout_filename)
        if not os.path.isfile(cutout_path):
            try:
                create_background_cutout(
                    os.path.join(UPLOAD_DIR, filename),
                    cutout_path,
                )
            except (RuntimeError, MemoryError) as error:
                app.logger.error("Local background removal is unavailable: %s", error)
                return send_from_directory(UPLOAD_DIR, filename)
        return send_from_directory(CUTOUT_DIR, cutout_filename, mimetype="image/png")
    return send_from_directory(UPLOAD_DIR, filename)


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": f"The upload is too large. Choose up to {MAX_MATCH_IMAGES} images, each under 8 MB."}), 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
