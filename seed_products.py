"""Seed categories + products from static/images (or static/images/images)."""
import os
import re
import django
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cakestory.settings")
django.setup()

from shop.models import Category, Product

BASE_DIR = Path(__file__).resolve().parent
# Prefer nested images/images if present (user preference), else images/
nested = BASE_DIR / "static" / "images" / "images"
flat = BASE_DIR / "static" / "images"
if nested.exists() and any(nested.iterdir()):
    IMAGES_DIR = nested
    IMAGE_PREFIX = "images/images"
else:
    IMAGES_DIR = flat
    IMAGE_PREFIX = "images"

PREFIX_MAP = {
    "hbd": ("Birthday Cakes", "birthday-cakes"),
    "anni": ("Anniversary Cakes", "anniversary-cakes"),
    "choco": ("Chocolate Cakes", "chocolate-cakes"),
    "van": ("Vanilla Cakes", "vanilla-cakes"),
    "photo": ("Photo Cakes", "photo-cakes"),
    "cup": ("Cup Cakes", "cup-cakes"),
    "pas": ("Pastries", "pastries"),
    "th": ("Theme Cakes", "theme-cakes"),
}
PRICE_MAP = {
    "birthday-cakes": Decimal("799"),
    "anniversary-cakes": Decimal("899"),
    "chocolate-cakes": Decimal("849"),
    "vanilla-cakes": Decimal("749"),
    "photo-cakes": Decimal("999"),
    "cup-cakes": Decimal("399"),
    "pastries": Decimal("149"),
    "theme-cakes": Decimal("1099"),
}
NAME_PREFIX = {
    "birthday-cakes": "Birthday Cake",
    "anniversary-cakes": "Anniversary Cake",
    "chocolate-cakes": "Chocolate Cake",
    "vanilla-cakes": "Vanilla Cake",
    "photo-cakes": "Photo Cake",
    "cup-cakes": "Cup Cake",
    "pastries": "Pastry",
    "theme-cakes": "Theme Cake",
}

def get_prefix(filename):
    name = filename.lower()
    for prefix in ("photo", "choco", "anni", "hbd", "cup", "pas", "van", "th"):
        if name.startswith(prefix):
            return prefix
    return None

def main():
    if not IMAGES_DIR.exists():
        print("Images folder not found:", IMAGES_DIR)
        return
    slug_to_cat = {}
    for prefix, (cname, cslug) in PREFIX_MAP.items():
        cat, created = Category.objects.get_or_create(slug=cslug, defaults={"name": cname})
        slug_to_cat[cslug] = cat
        print(("Created" if created else "Exists"), "category:", cslug)
    created = skipped = 0
    for fname in sorted(os.listdir(IMAGES_DIR)):
        if not fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            continue
        prefix = get_prefix(fname)
        if not prefix:
            skipped += 1
            continue
        cname, cslug = PREFIX_MAP[prefix]
        category = slug_to_cat[cslug]
        num_match = re.search(r"(\d+)", fname)
        num = num_match.group(1) if num_match else "1"
        product_name = f"{NAME_PREFIX[cslug]} {num}"
        image_path = fname
        if Product.objects.filter(category=category, name=product_name).exists():
            skipped += 1
            continue
        price = PRICE_MAP[cslug] + Decimal(int(num) % 7) * Decimal("20")
        Product.objects.create(
            category=category, name=product_name,
            description=f"Delicious {cname.lower()} – freshly baked.",
            price=price, image=image_path, available=True,
        )
        created += 1
        print(f"OK: {product_name} | Rs {price} | {image_path}")
    print("Created:", created, "Skipped:", skipped)
    print("Products:", Product.objects.count())

if __name__ == "__main__":
    main()
