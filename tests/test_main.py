import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta

from app.database import Base, get_db
from app.main import app
from app import models

from sqlalchemy.pool import StaticPool

# In-memory SQLite for testing with StaticPool to share connection across threads/sessions
SQLALCHEMY_DATABASE_URL = "sqlite://"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(name="db_session")
def fixture_db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(name="client")
def fixture_client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()

def test_full_flow(client):
    # 1. Create a user
    response = client.post("/users", json={"id": "john_doe"})
    assert response.status_code == 201
    assert response.json()["id"] == "john_doe"
    assert response.json()["withdrawable_balance"] == 0.0

    # 2. Create three sales for the user (exactly as the assignment example)
    # john_doe has 3 sales of brand_1, pending, with earning 40 each.
    for _ in range(3):
        response = client.post("/sales", json={
            "userId": "john_doe",
            "brand": "brand_1",
            "earning": 40.0
        })
        assert response.status_code == 201
        assert response.json()["status"] == "pending"

    # Get user summary and verify total pending earnings is 120
    response = client.get("/users/john_doe/summary")
    assert response.status_code == 200
    data = response.json()
    assert len(data["sales"]) == 3
    assert sum(s["earning"] for s in data["sales"]) == 120.0
    assert data["withdrawable_balance"] == 0.0

    # 3. Run Advance Payout Job
    response = client.post("/jobs/advance-payout")
    assert response.status_code == 200
    payouts = response.json()
    assert len(payouts) == 3
    for p in payouts:
        assert p["amount"] == 4.0  # 10% of 40
        assert p["status"] == "completed"
        assert p["type"] == "advance"

    # Verify user's withdrawable balance is now 12.0
    response = client.get("/users/john_doe/summary")
    data = response.json()
    assert data["withdrawable_balance"] == 12.0

    # Run Advance Payout Job again - should not pay out again (idempotency check)
    response = client.post("/jobs/advance-payout")
    assert response.status_code == 200
    assert len(response.json()) == 0

    # 4. Reconcile sales: 1 rejected, 2 approved
    sales = data["sales"]
    reconciliations = [
        {"sale_id": sales[0]["id"], "status": "rejected"},
        {"sale_id": sales[1]["id"], "status": "approved"},
        {"sale_id": sales[2]["id"], "status": "approved"}
    ]
    response = client.post("/sales/reconcile", json={"reconciliations": reconciliations})
    assert response.status_code == 200
    reconciled_sales = response.json()
    assert len(reconciled_sales) == 3

    # Check adjustment calculations:
    # Rejected sale: earning 40, advance paid 4. Adjustment should be -4.
    # Approved sale: earning 40, advance paid 4. Adjustment should be 40 - 4 = 36.
    # Total adjustment = -4 + 36 + 36 = 68.
    # New withdrawable balance should be 12 (previous balance) + 68 = 80.
    # Wait, the assignment states:
    # "Total Final Payout = -₹4 + ₹36 + ₹36 = ₹68."
    # Since they already received ₹12 as advance, the total payout they receive overall is ₹12 (advance) + ₹68 (final) = ₹80.
    # Let's verify withdrawable balance is indeed 80.
    response = client.get("/users/john_doe/summary")
    data = response.json()
    assert data["withdrawable_balance"] == 80.0

def test_withdrawal_restrictions_and_recovery(client, db_session):
    # Create user and give them balance
    client.post("/users", json={"id": "jane_doe"})
    user = db_session.query(models.User).filter(models.User.id == "jane_doe").first()
    user.withdrawable_balance = 100.0
    db_session.commit()

    # 1. Initiate first withdrawal of 50
    response = client.post("/withdrawals", json={"user_id": "jane_doe", "amount": 50.0})
    assert response.status_code == 201
    payout = response.json()
    assert payout["amount"] == 50.0
    assert payout["status"] == "pending"
    assert payout["type"] == "withdrawal"
    
    # User's balance should be 50
    response = client.get("/users/jane_doe/summary")
    assert response.json()["withdrawable_balance"] == 50.0

    # 2. Try to initiate second withdrawal within 24 hours - should be restricted
    response = client.post("/withdrawals", json={"user_id": "jane_doe", "amount": 10.0})
    assert response.status_code == 400
    assert "withdrawal restricted" in response.json()["detail"].lower()

    # 3. Simulate Payout Recovery (Failed/Cancelled/Rejected Payout)
    # Update payout status to failed
    response = client.patch(f"/payouts/{payout['id']}/status", json={"status": "failed"})
    assert response.status_code == 200
    assert response.json()["status"] == "failed"

    # User's balance should be restored to 100
    response = client.get("/users/jane_doe/summary")
    assert response.json()["withdrawable_balance"] == 100.0

    # Since the withdrawal failed, they should be able to initiate another withdrawal now
    response = client.post("/withdrawals", json={"user_id": "jane_doe", "amount": 60.0})
    assert response.status_code == 201
    new_payout = response.json()
    assert new_payout["amount"] == 60.0
    assert new_payout["status"] == "pending"

    # Balance should be 40
    response = client.get("/users/jane_doe/summary")
    assert response.json()["withdrawable_balance"] == 40.0
