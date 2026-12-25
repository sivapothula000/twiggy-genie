import json
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.models import models as _models
from app.services.seed import seed_database


DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"


def test_supplied_dataset_counts():
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    assert len(restaurants) == 120
    assert len(dishes) == 3000
    assert {r["id"] for r in restaurants} == {f"R{i:03d}" for i in range(1, 121)}
    assert {d["id"] for d in dishes} == {f"D{i:04d}" for i in range(1, 3001)}


def test_seed_is_idempotent(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        first = seed_database(db, DATASET_DIR)
        second = seed_database(db, DATASET_DIR)
        assert first == {"restaurants": 120, "dishes": 3000}
        assert second == first
    finally:
        db.close()
