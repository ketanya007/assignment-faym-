from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from .database import engine, Base, get_db
from . import schemas, crud

# Initialize database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="User Payout Management System",
    description="API for managing affiliate sale payouts, advance payouts, and withdrawal recovery.",
    version="1.0.0"
)

@app.post("/users", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = crud.get_user(db, user_id=user.id)
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User already exists"
        )
    return crud.create_user(db, user_id=user.id)

@app.post("/sales", response_model=schemas.SaleResponse, status_code=status.HTTP_201_CREATED)
def create_sale(sale: schemas.SaleCreate, db: Session = Depends(get_db)):
    return crud.create_sale(db, sale=sale)

@app.post("/jobs/advance-payout", response_model=List[schemas.PayoutResponse])
def run_advance_payout(db: Session = Depends(get_db)):
    """Runs the advance payout job to process 10% advance on pending sales."""
    return crud.run_advance_payout_job(db)

@app.post("/sales/reconcile", response_model=List[schemas.SaleResponse])
def reconcile_sales(reconcile_req: schemas.ReconcileRequest, db: Session = Depends(get_db)):
    """Admin endpoint to reconcile pending sales to approved or rejected status."""
    return crud.reconcile_sales(db, reconciliations=reconcile_req)

@app.post("/withdrawals", response_model=schemas.PayoutResponse, status_code=status.HTTP_201_CREATED)
def initiate_withdrawal(request: schemas.WithdrawalRequest, db: Session = Depends(get_db)):
    """Initiates a payout withdrawal for a user, enforcing withdrawal limits and balance checks."""
    return crud.initiate_withdrawal(db, request=request)

@app.patch("/payouts/{payout_id}/status", response_model=schemas.PayoutResponse)
def update_payout_status(payout_id: str, status_update: schemas.PayoutStatusUpdate, db: Session = Depends(get_db)):
    """Updates payout status (can trigger Failed Payout Recovery for withdrawals)."""
    return crud.update_payout_status(db, payout_id=payout_id, new_status=status_update.status)

@app.get("/users/{user_id}/summary", response_model=schemas.UserPayoutSummary)
def get_user_summary(user_id: str, db: Session = Depends(get_db)):
    """Fetches user balance, sales list, and payout history."""
    return crud.get_user_payout_summary(db, user_id=user_id)
