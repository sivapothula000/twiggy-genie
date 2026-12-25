from app.core.config import settings
from app.database import Base, SessionLocal, engine
from app.models import models as _models
from app.services.seed import seed_database


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        counts = seed_database(db, settings.dataset_dir)
        print(counts)
    finally:
        db.close()


if __name__ == "__main__":
    main()
