from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from . import models, schemas

# User operations
def get_user(db: Session, user_id: str):
    return db.query(models.User).filter(models.User.id == user_id).first()

def create_user(db: Session, user_id: str):
    db_user = models.User(id=user_id, withdrawable_balance=0.0)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def get_or_create_user(db: Session, user_id: str):
    user = get_user(db, user_id)
    if not user:
        user = create_user(db, user_id)
    return user

# Sale operations
def create_sale(db: Session, sale: schemas.SaleCreate):
    # Ensure user exists
    get_or_create_user(db, sale.userId)
    
    db_sale = models.Sale(
        user_id=sale.userId,
        brand=sale.brand,
        status="pending",
        earning=sale.earning,
        advance_status="none",
        advance_amount=0.0,
        final_adjustment=0.0
    )
    db.add(db_sale)
    db.commit()
    db.refresh(db_sale)
    return db_sale

# Advance Payout Job
def run_advance_payout_job(db: Session):
    # Find all sales with status = 'pending' and advance_status = 'none'
    eligible_sales = db.query(models.Sale).filter(
        models.Sale.status == "pending",
        models.Sale.advance_status == "none"
    ).all()

    processed_payouts = []
    
    for sale in eligible_sales:
        user = get_or_create_user(db, sale.user_id)
        
        # Calculate 10% advance payout
        advance_amt = round(sale.earning * 0.10, 2)
        
        # Create payout record
        payout = models.Payout(
            user_id=sale.user_id,
            amount=advance_amt,
            status="completed",
            type="advance",
            sale_id=sale.id
        )
        db.add(payout)
        
        # Update user's withdrawable balance
        user.withdrawable_balance = round(user.withdrawable_balance + advance_amt, 2)
        
        # Update sale status
        sale.advance_status = "paid"
        sale.advance_amount = advance_amt
        
        processed_payouts.append(payout)
        
    db.commit()
    for p in processed_payouts:
        db.refresh(p)
    return processed_payouts

# Reconciliation
def reconcile_sales(db: Session, reconciliations: schemas.ReconcileRequest):
    updated_sales = []
    for item in reconciliations.reconciliations:
        sale = db.query(models.Sale).filter(models.Sale.id == item.sale_id).first()
        if not sale:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Sale with ID {item.sale_id} not found"
            )
            
        if sale.status != "pending":
            # Already reconciled
            continue
            
        user = get_or_create_user(db, sale.user_id)
        
        if item.status == "approved":
            # Approved sale: remaining payout = earning - advance_amount
            final_adj = round(sale.earning - sale.advance_amount, 2)
        elif item.status == "rejected":
            # Rejected sale: adjustment = -advance_amount
            final_adj = round(-sale.advance_amount, 2)
        else:
            continue
            
        # Update user's withdrawable balance
        user.withdrawable_balance = round(user.withdrawable_balance + final_adj, 2)
        
        # Update sale fields
        sale.status = item.status
        sale.final_adjustment = final_adj
        
        updated_sales.append(sale)
        
    db.commit()
    for s in updated_sales:
        db.refresh(s)
    return updated_sales

# Withdrawal
def initiate_withdrawal(db: Session, request: schemas.WithdrawalRequest):
    user = get_user(db, request.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
        
    # Check 24-hour restriction
    # Get all active (not failed/cancelled/rejected) withdrawal payouts in the last 24 hours
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    recent_withdrawal = db.query(models.Payout).filter(
        models.Payout.user_id == user.id,
        models.Payout.type == "withdrawal",
        models.Payout.status.notin_(["failed", "cancelled", "rejected"]),
        models.Payout.created_at >= twenty_four_hours_ago
    ).first()
    
    if recent_withdrawal:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Withdrawal restricted: Only one payout withdrawal is allowed every 24 hours."
        )
        
    # Check if user has enough balance
    if user.withdrawable_balance < request.amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient balance. Available: {user.withdrawable_balance}"
        )
        
    # Deduct from withdrawable balance
    user.withdrawable_balance = round(user.withdrawable_balance - request.amount, 2)
    
    # Create withdrawal payout record
    payout = models.Payout(
        user_id=user.id,
        amount=request.amount,
        status="pending",
        type="withdrawal"
    )
    db.add(payout)
    db.commit()
    db.refresh(payout)
    return payout

# Failed Payout Recovery / Update status
def update_payout_status(db: Session, payout_id: str, new_status: str):
    payout = db.query(models.Payout).filter(models.Payout.id == payout_id).first()
    if not payout:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payout not found"
        )
        
    old_status = payout.status
    if old_status == new_status:
        return payout
        
    # Check if recovery is triggered:
    # If the payout is a withdrawal and we transition from an active status to a failure status (failed, cancelled, rejected)
    failure_statuses = ["failed", "cancelled", "rejected"]
    if payout.type == "withdrawal" and new_status in failure_statuses and old_status not in failure_statuses:
        user = get_user(db, payout.user_id)
        if user:
            # Revert the balance
            user.withdrawable_balance = round(user.withdrawable_balance + payout.amount, 2)
            
    payout.status = new_status
    db.commit()
    db.refresh(payout)
    return payout

def get_user_payout_summary(db: Session, user_id: str):
    user = get_user(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    sales = db.query(models.Sale).filter(models.Sale.user_id == user_id).all()
    payouts = db.query(models.Payout).filter(models.Payout.user_id == user_id).all()
    
    return {
        "userId": user.id,
        "withdrawable_balance": user.withdrawable_balance,
        "sales": sales,
        "payout_history": payouts
    }
