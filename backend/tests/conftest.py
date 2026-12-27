import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app import main
from app.models import MenuItem, Restaurant


@pytest.fixture()
def client():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.state.test_session_factory = TestSession
    Base.metadata.create_all(test_engine)
    with TestClient(app) as test_client:
        with TestSession() as db:
            db.add_all([
                Restaurant(
                    id="R001", name="Chaat Hub 1", city="Bengaluru", cuisine="South Indian",
                    description="South Indian favourites.", lat=13.04, lng=77.61,
                    rating=4.7, open_hours="00:00-00:00", is_open=True, price_band=2,
                ),
                Restaurant(
                    id="R002", name="Closed Kitchen", city="Bengaluru", cuisine="North Indian",
                    description="Closed restaurant.", lat=13.04, lng=77.61,
                    rating=4.1, open_hours="00:00-00:00", is_open=False, price_band=2,
                ),
            ])
            db.flush()
            db.add_all([
                MenuItem(
                    id="D0001", restaurant_id="R001", name="Mysore Masala Dosa",
                    description="South Indian · spice 4/5 · 10 min", category="South Indian",
                    price=343, image_url="emoji:🥬", dietary_tags="vegetarian",
                    available=True, veg_type="veg", jain_friendly=False, spice_level=4,
                    allergens="", prep_minutes=10, rating=4.1,
                ),
                MenuItem(
                    id="D0002", restaurant_id="R001", name="Rava Upma",
                    description="South Indian · spice 1/5 · 10 min", category="South Indian",
                    price=250, image_url="emoji:🥬", dietary_tags="vegetarian,jain",
                    available=True, veg_type="veg", jain_friendly=True, spice_level=1,
                    allergens="gluten,tree_nut", prep_minutes=10, rating=4.6,
                ),
                MenuItem(
                    id="D0003", restaurant_id="R002", name="Paneer Biryani",
                    description="North Indian · spice 3/5 · 20 min", category="North Indian",
                    price=420, image_url="emoji:🥬", dietary_tags="vegetarian",
                    available=True, veg_type="veg", jain_friendly=False, spice_level=3,
                    allergens="dairy", prep_minutes=20, rating=4.5,
                ),
            ])
            db.commit()
        yield test_client
    app.dependency_overrides.clear()
    test_engine.dispose()


def register(client, email="one@example.com"):
    response = client.post("/api/auth/register", json={
        "name": "Jamie Green", "email": email, "password": "good-food-password",
    })
    assert response.status_code == 201
    return response.json()["access_token"]
