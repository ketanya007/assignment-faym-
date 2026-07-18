from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

# Sale Schemas
class SaleCreate(BaseModel):
    userId: str = Field(..., alias="userId")
    brand: str
    earning: float = Field(..., ge=0.0)

    class Config:
        populate_by_name = True

class SaleResponse(BaseModel):
    id: int
    user_id: str
    brand: str
    status: str
    earning: float
    advance_status: str
    advance_amount: float
    final_adjustment: float
    created_at: datetime

    class Config:
        from_attributes = True

# Payout Schemas
class PayoutResponse(BaseModel):
    id: str
    user_id: str
    amount: float
    status: str
    type: str
    sale_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True

# User Schemas
class UserCreate(BaseModel):
    id: str

class UserResponse(BaseModel):
    id: str
    withdrawable_balance: float
    created_at: datetime

    class Config:
        from_attributes = True

class UserPayoutSummary(BaseModel):
    userId: str
    withdrawable_balance: float
    sales: List[SaleResponse]
    payout_history: List[PayoutResponse]

# Reconciliation Schemas
class ReconcileSaleItem(BaseModel):
    sale_id: int
    status: str = Field(..., pattern="^(approved|rejected)$")

class ReconcileRequest(BaseModel):
    reconciliations: List[ReconcileSaleItem]

# Withdrawal Schemas
class WithdrawalRequest(BaseModel):
    user_id: str
    amount: float = Field(..., gt=0.0)

# Status Update Schema (for failure recovery simulation)
class PayoutStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(completed|cancelled|rejected|failed)$")
