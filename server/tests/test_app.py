import io
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from werkzeug.datastructures import MultiDict

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["ILMU_API_KEY"] = ""
os.environ["ENABLE_DEMO_ACCOUNT"] = "true"

from PIL import Image

import app as wardrobe_app


class WardrobeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        wardrobe_app.DATA_DIR = os.path.join(cls.temp_dir.name, "data")
        wardrobe_app.DB_PATH = os.path.join(wardrobe_app.DATA_DIR, "test.sqlite3")
        wardrobe_app.CUTOUT_DIR = os.path.join(wardrobe_app.DATA_DIR, "cutouts")
        wardrobe_app.UPLOAD_DIR = os.path.join(cls.temp_dir.name, "uploads")
        wardrobe_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        cls.client = wardrobe_app.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def setUp(self):
        if os.path.exists(wardrobe_app.DB_PATH):
            os.remove(wardrobe_app.DB_PATH)
        os.makedirs(wardrobe_app.UPLOAD_DIR, exist_ok=True)
        for filename in os.listdir(wardrobe_app.UPLOAD_DIR):
            os.remove(os.path.join(wardrobe_app.UPLOAD_DIR, filename))
        self.client.post("/api/auth/logout")

    @staticmethod
    def image_upload():
        buffer = io.BytesIO()
        Image.new("RGB", (20, 20), color="#c9aa92").save(buffer, format="JPEG")
        buffer.seek(0)
        return buffer

    def test_root_confirms_server_connection(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "Connected to server")

    def register(self, email="mum@example.com"):
        return self.client.post(
            "/api/auth/register",
            json={"email": email, "password": "a-secure-password"},
        )

    def add_wardrobe_item(self, category="Clothing", name="Blue kurung"):
        return self.client.post(
            "/api/wardrobe",
            data={
                "name": name,
                "category": category,
                "color": "Navy",
                "pattern": "Plain",
                "occasion": "Kenduri",
                "formality": "Formal",
                "image": (self.image_upload(), "kurung.jpg"),
            },
            content_type="multipart/form-data",
        )

    def test_wardrobe_requires_an_account(self):
        response = self.client.get("/api/wardrobe")
        self.assertEqual(response.status_code, 401)

    def test_demo_login_creates_shared_demo_account_on_first_use(self):
        response = self.client.post(
            "/api/auth/login",
            json={
                "email": "demo@mumstylist.local",
                "password": "MumStylistDemo2026!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["user"]["email"], "demo@mumstylist.local")

        self.client.post("/api/auth/logout")
        registration = self.client.post(
            "/api/auth/register",
            json={
                "email": "demo@mumstylist.local",
                "password": "another-secure-password",
            },
        )
        self.assertEqual(registration.status_code, 409)

    def test_demo_login_repairs_an_existing_account_with_a_stale_password(self):
        conn = wardrobe_app.get_db()
        conn.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (
                "demo@mumstylist.local",
                wardrobe_app.generate_password_hash("old-demo-password"),
                wardrobe_app.now_iso(),
            ),
        )
        conn.commit()
        conn.close()

        response = self.client.post(
            "/api/auth/login",
            json={
                "email": "demo@mumstylist.local",
                "password": "MumStylistDemo2026!",
            },
        )
        self.assertEqual(response.status_code, 200)

    def test_disabled_demo_account_has_a_specific_error(self):
        with patch.object(wardrobe_app, "DEMO_ACCOUNT_ENABLED", False):
            response = self.client.post(
                "/api/auth/login",
                json={
                    "email": "demo@mumstylist.local",
                    "password": "MumStylistDemo2026!",
                },
            )
        self.assertEqual(response.status_code, 403)
        self.assertIn("disabled", response.json["error"])

    def test_registered_user_can_add_and_retrieve_private_wardrobe(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        created = self.add_wardrobe_item()
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json["category"], "Clothing")

        self.client.post("/api/auth/logout")
        self.assertEqual(self.register("another@example.com").status_code, 201)
        self.assertEqual(self.client.get("/api/wardrobe").json, [])
        self.assertEqual(self.client.get(created.json["image_url"]).status_code, 404)
        self.assertEqual(self.client.get(created.json["cutout_image_url"]).status_code, 404)

    def test_owned_cutout_route_returns_cached_transparent_png(self):
        self.register()
        created = self.add_wardrobe_item()
        self.assertEqual(created.status_code, 201)

        def write_cutout(_source_path, output_path):
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(output_path, format="PNG")

        with patch.object(wardrobe_app, "create_background_cutout", side_effect=write_cutout) as make_cutout:
            response = self.client.get(created.json["cutout_image_url"])
            cached_response = self.client.get(created.json["cutout_image_url"])

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        self.assertEqual(cached_response.status_code, 200)
        make_cutout.assert_called_once()
        response.close()
        cached_response.close()

    def test_hat_and_bracelet_can_be_saved_as_wardrobe_categories(self):
        self.assertEqual(self.register().status_code, 201)
        hat = self.add_wardrobe_item(category="Hat", name="Sun hat")
        bracelet = self.add_wardrobe_item(category="Bracelet", name="Gold bracelet")

        self.assertEqual(hat.status_code, 201)
        self.assertEqual(bracelet.status_code, 201)
        self.assertEqual(
            {item["category"] for item in self.client.get("/api/wardrobe").json},
            {"Hat", "Bracelet"},
        )

    def test_matching_explains_when_ai_key_is_missing(self):
        self.register()
        self.add_wardrobe_item()
        response = self.client.post(
            "/api/matches/analyze",
            data={
                "occasion": "Kenduri",
                "wardrobe_item_ids": json.dumps([1]),
                "screenshot": (self.image_upload(), "shopping.jpg"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.json["error"])

    def test_match_without_selection_sends_no_wardrobe_items(self):
        self.register()
        first = self.add_wardrobe_item(name="Blue kurung")
        second = self.add_wardrobe_item(category="Shoes", name="Cream shoes")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)

        ai_client = Mock()
        ai_client.chat.completions.create.return_value = Mock(
            choices=[
                Mock(
                    message=Mock(
                        content=json.dumps(
                            {
                                "score_breakdown": {
                                    "color_harmony": 80,
                                    "occasion_formality": 100,
                                    "item_role_fit": 90,
                                    "wardrobe_accessory_coordination": 60,
                                    "pattern_style_cohesion": 90,
                                },
                                "explanation": "The warm tones work well together.",
                                "pairings": [],
                                "clashes": [],
                                "missing_pieces": [],
                            }
                        )
                    )
                )
            ]
        )
        with patch.object(wardrobe_app, "get_ai_client", return_value=ai_client):
            response = self.client.post(
                "/api/matches/analyze",
                data={
                    "occasion": "Kenduri",
                    "wardrobe_item_ids": json.dumps([]),
                    "screenshot": (self.image_upload(), "shopping.jpg"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        content = ai_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertEqual(sum(part["type"] == "image_url" for part in content), 1)
        self.assertEqual(response.json["wardrobe_items"], [])

    def test_match_can_be_liked_and_retrieved_from_saved_looks(self):
        self.register()
        self.add_wardrobe_item()
        ai_client = Mock()
        ai_client.chat.completions.create.return_value = Mock(
            choices=[
                Mock(
                    message=Mock(
                        content=json.dumps(
                            {
                                "score_breakdown": {
                                    "color_harmony": 80,
                                    "occasion_formality": 100,
                                    "item_role_fit": 90,
                                    "wardrobe_accessory_coordination": 60,
                                    "pattern_style_cohesion": 90,
                                },
                                "explanation": "The warm tones work well together.",
                                "pairings": ["ID 1: Blue kurung complements this piece."],
                                "clashes": [],
                                "missing_pieces": [],
                            }
                        )
                    )
                )
            ]
        )
        with patch.object(wardrobe_app, "get_ai_client", return_value=ai_client):
            response = self.client.post(
                "/api/matches/analyze",
                data={
                    "occasion": "Kenduri",
                    "target_item": "Hat",
                    "wardrobe_item_ids": json.dumps([1]),
                    "screenshot": (self.image_upload(), "shopping.jpg"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["score"], 82)
        self.assertEqual(response.json["score_breakdown"]["occasion_formality"], 100)
        self.assertEqual(response.json["score_breakdown"]["item_role_fit"], 90)
        self.assertEqual(response.json["target_item"], "Hat")
        self.assertEqual(len(response.json["wardrobe_items"]), 1)
        self.assertEqual(response.json["wardrobe_items"][0]["name"], "Blue kurung")
        image_response = self.client.get(response.json["shopping_image_url"])
        self.assertEqual(image_response.status_code, 200)
        image_response.close()
        saved = self.client.patch(f"/api/matches/{response.json['id']}", json={"is_liked": True})
        self.assertEqual(saved.status_code, 200)
        saved_look = self.client.get("/api/matches").json[0]
        self.assertEqual(saved_look["is_liked"], True)
        self.assertEqual(saved_look["score"], 82)
        self.assertEqual(saved_look["target_item"], "Hat")
        self.assertEqual(saved_look["wardrobe_items"][0]["name"], "Blue kurung")
        self.assertEqual(saved_look["score_breakdown"]["color_harmony"], 80)

    def test_match_accepts_multiple_shopping_images_and_selected_wardrobe_items(self):
        self.register()
        top = self.add_wardrobe_item(name="Navy top")
        shoes = self.add_wardrobe_item(category="Shoes", name="Cream shoes")
        self.assertEqual(top.status_code, 201)
        self.assertEqual(shoes.status_code, 201)

        ai_client = Mock()
        ai_client.chat.completions.create.return_value = Mock(
            choices=[
                Mock(
                    message=Mock(
                        content=json.dumps(
                            {
                                "score_breakdown": {
                                    "color_harmony": 80,
                                    "occasion_formality": 80,
                                    "item_role_fit": 90,
                                    "wardrobe_accessory_coordination": 90,
                                    "pattern_style_cohesion": 80,
                                },
                                "explanation": "The pieces create a coordinated outfit.",
                                "pairings": [f"ID {top.json['id']}: The top coordinates well."],
                                "clashes": [],
                                "missing_pieces": [],
                            }
                        )
                    )
                )
            ]
        )
        request_data = MultiDict(
            [
                ("occasion", "Kenduri"),
                ("shopping_categories", json.dumps(["Top", "Shoes"])),
                ("wardrobe_item_ids", json.dumps([top.json["id"], shoes.json["id"]])),
                ("shopping_images", (self.image_upload(), "top.jpg")),
                ("shopping_images", (self.image_upload(), "shoes.jpg")),
            ]
        )
        with patch.object(wardrobe_app, "get_ai_client", return_value=ai_client):
            response = self.client.post(
                "/api/matches/analyze",
                data=request_data,
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["target_item"] for item in response.json["shopping_items"]], ["Top", "Shoes"])
        self.assertEqual(len(response.json["wardrobe_items"]), 2)
        self.assertEqual(
            {item["id"] for item in response.json["wardrobe_items"]},
            {top.json["id"], shoes.json["id"]},
        )
        content = ai_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertEqual(sum(part["type"] == "image_url" for part in content), 4)
        self.assertIn("one intended outfit", content[0]["text"])

        self.client.patch(f"/api/matches/{response.json['id']}", json={"is_saved": True})
        saved = self.client.get("/api/matches").json[0]
        self.assertEqual(len(saved["shopping_items"]), 2)
        for item in saved["shopping_items"]:
            image_response = self.client.get(item["image_url"])
            self.assertEqual(image_response.status_code, 200)
            image_response.close()

    def test_existing_match_database_gets_new_match_columns(self):
        legacy_path = os.path.join(self.temp_dir.name, "legacy.sqlite3")
        legacy_db = sqlite3.connect(legacy_path)
        legacy_db.execute(
            """CREATE TABLE matches (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                shopping_filename TEXT NOT NULL,
                score INTEGER NOT NULL,
                explanation TEXT NOT NULL,
                pairings TEXT NOT NULL,
                clashes TEXT NOT NULL,
                missing_pieces TEXT NOT NULL,
                is_liked INTEGER NOT NULL DEFAULT 0,
                is_saved INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )"""
        )
        legacy_db.close()

        original_path = wardrobe_app.DB_PATH
        try:
            wardrobe_app.DB_PATH = legacy_path
            conn = wardrobe_app.get_db()
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(matches)")}
            conn.close()
        finally:
            wardrobe_app.DB_PATH = original_path

        self.assertIn("score_breakdown", columns)
        self.assertIn("target_item", columns)
        self.assertIn("shopping_filenames", columns)
        self.assertIn("shopping_categories", columns)
        self.assertEqual(wardrobe_app.normalize_ai_result(json.dumps({
            "score_breakdown": {
                "color_harmony": 80,
                "occasion_formality": 100,
                "item_role_fit": 90,
                "wardrobe_accessory_coordination": 60,
                "pattern_style_cohesion": 90,
            },
            "explanation": "A test result.",
            "pairings": [],
            "clashes": [],
            "missing_pieces": [],
        }))["score"], 82)


if __name__ == "__main__":
    unittest.main()
