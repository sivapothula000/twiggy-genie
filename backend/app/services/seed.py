import csv
import json
from pathlib import Path
from sqlalchemy.orm import Session
from app.models.models import Dish, Restaurant


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(path: Path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def optional_float(value):
    if value in (None, ""):
        return None
    return float(value)


def optional_int(value):
    if value in (None, ""):
        return None
    return int(value)


def csv_bool(value):
    return str(value).strip().lower() in ("true", "1", "yes")


def normalize_restaurants(items: list[dict], from_csv: bool):
    if not from_csv:
        return items
    return [{
        "id": item["id"],
        "name": item["name"],
        "city": item.get("city") or None,
        "cuisine": item.get("cuisine") or None,
        "description": item.get("description") or None,
        "lat": optional_float(item.get("lat")),
        "lng": optional_float(item.get("lng")),
        "rating": optional_float(item.get("rating")),
        "open_hours": item.get("open_hours") or None,
        "is_open": csv_bool(item.get("is_open", "true")),
        "price_band": optional_int(item.get("price_band")),
    } for item in items]


def normalize_dishes(items: list[dict], from_csv: bool):
    if not from_csv:
        return items
    return [{
        "id": item["id"],
        "restaurant_id": item["restaurant_id"],
        "name": item["name"],
        "veg_type": item.get("veg_type") or None,
        "jain_friendly": csv_bool(item.get("jain_friendly")),
        "spice_level": optional_int(item.get("spice_level")),
        "allergens": [a.strip() for a in (item.get("allergens") or "").split(";") if a.strip()],
        "price": float(item["price"]),
        "prep_minutes": optional_int(item.get("prep_minutes")),
        "rating": optional_float(item.get("rating")),
    } for item in items]


def seed_database(db: Session, dataset_dir: str | Path) -> dict[str, int]:
    dataset_dir = Path(dataset_dir)
    restaurants_path = dataset_dir / "restaurants.json"
    dishes_path = dataset_dir / "dishes.json"
    csv_restaurants_path = dataset_dir / "restaurants.csv"
    csv_dishes_path = dataset_dir / "dishes.csv"
    if restaurants_path.exists() and dishes_path.exists():
        restaurants = load_json(restaurants_path)
        dishes = load_json(dishes_path)
        restaurants = normalize_restaurants(restaurants, False)
        dishes = normalize_dishes(dishes, False)
    elif csv_restaurants_path.exists() and csv_dishes_path.exists():
        restaurants = normalize_restaurants(load_csv(csv_restaurants_path), True)
        dishes = normalize_dishes(load_csv(csv_dishes_path), True)
    else:
        raise FileNotFoundError("A matching JSON or CSV dataset pair is required")

    for item in restaurants:
        if db.get(Restaurant, str(item["id"])) is None:
            db.add(Restaurant(
                id=str(item["id"]),
                name=item["name"],
                city=item.get("city"),
                cuisine=item.get("cuisine"),
                description=item.get("description"),
                lat=item.get("lat"),
                lng=item.get("lng"),
                rating=item.get("rating"),
                open_hours=item.get("open_hours"),
                is_open=item.get("is_open", True),
                price_band=item.get("price_band"),
            ))

    for item in dishes:
        if db.get(Dish, str(item["id"])) is None:
            allergens = item.get("allergens") or []
            db.add(Dish(
                id=str(item["id"]),
                restaurant_id=str(item["restaurant_id"]),
                name=item["name"],
                veg_type=item.get("veg_type"),
                jain_friendly=item.get("jain_friendly", False),
                spice_level=item.get("spice_level"),
                allergens=allergens,
                price=float(item["price"]),
                prep_minutes=item.get("prep_minutes"),
                rating=item.get("rating"),
            ))
    db.commit()
    return {
        "restaurants": db.query(Restaurant).count(),
        "dishes": db.query(Dish).count(),
    }
