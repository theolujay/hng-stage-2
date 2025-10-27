import pytest
from fastapi.testclient import TestClient
from app import app, get_db
from database import Base, engine
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_and_teardown_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def test_refresh_countries():
    response = client.post("/countries/refresh")
    assert response.status_code == 200
    assert response.json() == {"message": "Data refreshed successfully."}


def test_get_countries():
    response = client.get("/countries")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_country():
    client.post("/countries/refresh")
    response = client.get("/countries/Nigeria")
    if response.status_code == 200:
        assert response.json()["name"] == "Nigeria"
    elif response.status_code == 404:
        pass


def test_delete_country():
    client.post("/countries/refresh")
    response = client.delete("/countries/Nigeria")
    if response.status_code == 200:
        assert response.json() == {"message": "Country Nigeria deleted successfully."}
    elif response.status_code == 404:
        pass


def test_get_status():
    response = client.get("/status")
    assert response.status_code == 200
    assert "total_countries" in response.json()
    assert "last_refreshed_at" in response.json()


def test_get_summary_image():
    client.post("/countries/refresh")
    response = client.get("/countries/image")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
