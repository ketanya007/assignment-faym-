import uuid
from datetime import datetime
from sqlalchemy import Column, String, Float, Integer, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, index=True)  # e.g., "john_doe"
    withdrawable_balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    sales = relationship("Sale", back_populates="user")
    payouts = relationship("Payout", back_populates="user")


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    brand = Column(String, nullable=False)
    status = Column(String, default="pending")  # "pending", "approved", "rejected"
    earning = Column(Float, nullable=False)
    
    # Track advance payout status and details
    advance_status = Column(String, default="none")  # "none", "paid"
    advance_amount = Column(Float, default=0.0)
    final_adjustment = Column(Float, default=0.0)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="sales")
    payouts = relationship("Payout", back_populates="sale")


class Payout(Base):
    __tablename__ = "payouts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    amount = Column(Float, nullable=False)
    status = Column(String, default="pending")  # "pending", "completed", "cancelled", "rejected", "failed"
    type = Column(String, nullable=False)  # "advance", "withdrawal"
    
    # Nullable, linking an advance payout to a specific sale
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="payouts")
    sale = relationship("Sale", back_populates="payouts")
