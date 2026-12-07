"""Seed the live demo account with wardrobe items and one saved look.

Usage: python seed_demo.py
Requires: requests (already a transitive dependency in requirements.txt).
"""

import sys

import requests

BASE = "https://jom-bina-mum-stylist.vercel.app"
UPLOADS = r"D:\Project\Hackathon\Jom Bina Mum Stylist\jom-bina-mum-stylist\server\uploads"
DEMO_EMAIL = "demo@mumstylist.local"
DEMO_PASSWORD = "MumStylistDemo2026!"

ITEMS = [
    ("ad7d130b350e469ba5ef5508a147198c.jpg", "Pink sweat pants", "Clothing", "Pink", "Plain", "Kenduri", "Formal"),
    ("5e031616d48f47a081bc61275a76606e.jpg", "Beige chiffon shawl", "Hijab", "Beige", "Plain", "Casual errands", "Casual"),
    ("69bb072cbbd04b20be7d38c3049f2995.jpg", "Black sling bag", "Bag", "Black", "Plain", "Office", "Smart casual"),
    ("2294e9ce0d3c4f70ad075006075d4d69.jpg", "Brown sneakers", "Shoes", "Brown", "Plain", "Kenduri", "Formal"),
    ("dd4856ff70ac4ab99b5e31e744bae01f.jpg", "Gold bangle bracelet", "Bracelet", "Gold", "Plain", "Kenduri", "Formal"),
]
SHOPPING_IMAGE = "79775cb740b24a36b6db2f24a948bbbf.jpg"


def main():
    session = requests.Session()
    login = session.post(f"{BASE}/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD}, timeout=120)
    login.raise_for_status()
    print("Logged into demo account")

    wardrobe = session.get(f"{BASE}/api/wardrobe", timeout=120)
    wardrobe.raise_for_status()
    existing = {item["name"] for item in wardrobe.json()}
    print(f"Demo wardrobe already has {len(existing)} items")

    for filename, name, category, color, pattern, occasion, formality in ITEMS:
        if name in existing:
            print(f"  skip (exists): {name}")
            continue
        with open(rf"{UPLOADS}\{filename}", "rb") as image:
            response = session.post(
                f"{BASE}/api/wardrobe",
                data={
                    "name": name,
                    "category": category,
                    "color": color,
                    "pattern": pattern,
                    "occasion": occasion,
                    "formality": formality,
                },
                files={"image": (filename, image, "image/jpeg")},
                timeout=120,
            )
        if response.status_code != 201:
            print(f"  FAILED {name}: {response.status_code} {response.text}")
            sys.exit(1)
        print(f"  added: {name} ({category})")

    saved = session.get(f"{BASE}/api/matches", timeout=120)
    saved.raise_for_status()
    if saved.json():
        print(f"Demo account already has {len(saved.json())} saved/liked looks; skipping match")
        return

    print("Running one live ILMU match (this can take ~30-60 seconds)...")
    with open(rf"{UPLOADS}\{SHOPPING_IMAGE}", "rb") as shopping:
        match = session.post(
            f"{BASE}/api/matches/analyze",
            data={"occasion": "Kenduri", "target_item": "Dress / kurung", "notes": "For a family kenduri next month"},
            files={"screenshot": ("shopping.jpg", shopping, "image/jpeg")},
            timeout=180,
        )
    if match.status_code != 200:
        print(f"Match FAILED: {match.status_code} {match.text}")
        sys.exit(1)
    result = match.json()
    print(f"  match score: {result['score']}/100")
    print(f"  pairings: {result['pairings']}")
    liked = session.patch(f"{BASE}/api/matches/{result['id']}", json={"is_liked": True}, timeout=120)
    liked.raise_for_status()
    print("  marked as liked — visible in Saved Looks")

    print("Seed complete.")


if __name__ == "__main__":
    main()
