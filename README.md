# SDE Intern Assignment: User Payout Management System & Failed Payout Recovery

A comprehensive, production-ready Low-Level Design (LLD) and working implementation for managing affiliate sale payouts, advance payout distributions, reconciliation adjustments, and payout failure recovery.

---

## 1. System Design & Architecture (LLD)

### Database Schema (ER Diagram)

The system uses three primary tables: `users`, `sales`, and `payouts` to support relational integrity, tracking, and auditability.

```mermaid
erDiagram
    users {
        string id PK "Unique identifier (e.g., john_doe)"
        decimal withdrawable_balance "Current balance available for withdrawal"
        datetime created_at
        datetime updated_at
    }
    sales {
        integer id PK "Auto-incrementing ID"
        string user_id FK "References users(id)"
        string brand "Brand associated with the sale"
        string status "pending | approved | rejected"
        decimal earning "Earning amount from the sale"
        string advance_status "none | paid"
        decimal advance_amount "10% of earning if paid"
        decimal final_adjustment "Adjustment calculated during reconciliation"
        datetime created_at
        datetime updated_at
    }
    payouts {
        string id PK "UUID"
        string user_id FK "References users(id)"
        decimal amount "Payout amount"
        string status "pending | completed | cancelled | rejected | failed"
        string type "advance | withdrawal"
        integer sale_id FK "References sales(id) (Nullable)"
        datetime created_at
        datetime updated_at
    }
    users ||--o{ sales : "has sales"
    users ||--o{ payouts : "has payouts"
    sales ||--o| payouts : "triggers advance payout"
```

### Class Design

The system separates concerns using clean architecture principles:
1. **Models (`app/models.py`)**: Defines SQLAlchemy relational tables/models.
2. **Schemas (`app/schemas.py`)**: Handles request-response data validation via Pydantic.
3. **CRUD Operations (`app/crud.py`)**: Implements atomic database operations and business logic transactions.
4. **REST APIs (`app/main.py`)**: Configures FastAPI endpoints, serialization, exception handling, and dependency injection.

---

## 2. API Documentation

### 1. Create User
* **Endpoint**: `POST /users`
* **Request Body**:
```json
{
  "id": "john_doe"
}
```
* **Description**: Registers a new user.

### 2. Create Sale
* **Endpoint**: `POST /sales`
* **Request Body**:
```json
{
  "userId": "john_doe",
  "brand": "brand_1",
  "earning": 40.0
}
```
* **Description**: Records a new affiliate sale under the status `pending`.

### 3. Run Advance Payout Job
* **Endpoint**: `POST /jobs/advance-payout`
* **Response**: List of processed advance payouts.
* **Description**: Identifies all `pending` sales that have not received an advance payout, issues a 10% advance payout, and updates the user's withdrawable balance.

### 4. Reconcile Sales
* **Endpoint**: `POST /sales/reconcile`
* **Request Body**:
```json
{
  "reconciliations": [
    { "sale_id": 1, "status": "rejected" },
    { "sale_id": 2, "status": "approved" },
    { "sale_id": 3, "status": "approved" }
  ]
}
```
* **Description**: Updates the statuses of sales and calculates the final payout adjustments:
  - **Approved**: Credited `earning - advance_amount`.
  - **Rejected**: Adjusted by `-advance_amount` (debited from withdrawable balance).

### 5. Initiate Withdrawal
* **Endpoint**: `POST /withdrawals`
* **Request Body**:
```json
{
  "user_id": "john_doe",
  "amount": 50.0
}
```
* **Description**: Allows a user to request a withdrawal from their balance. Enforces a 24-hour frequency limit and balance validation.

### 6. Update Payout Status (Failed Payout Recovery)
* **Endpoint**: `PATCH /payouts/{payout_id}/status`
* **Request Body**:
```json
{
  "status": "failed"
}
```
* **Description**: Updates payout status. If a `withdrawal` transitions to a failed state (`failed`, `cancelled`, or `rejected`), the system automatically credits the amount back to the user's withdrawable balance.

---

## 3. Handling Edge Cases & Failure Scenarios

1. **Idempotent Advance Payouts**:
   The `advance_status` on the `sales` table tracks whether a sale has already received an advance. The advance payout job checks this flag to ensure no sale is ever processed twice, preventing duplicate disbursements.

2. **Negative Balance on Rejection**:
   If a sale is rejected but the user has already withdrawn their balance, their withdrawable balance will correctly reflect a negative value (representing a debt to the system). This debt is adjusted against future earnings/sales automatically.

3. **24-Hour Withdrawal Restriction**:
   We search for existing withdrawals made in the last 24 hours. Payouts that have been refunded (marked `failed`, `cancelled`, or `rejected`) are ignored in this query, allowing the user to retry their withdrawal immediately.

4. **Race Conditions / Concurrency**:
   By using standard database transactions (`db.commit()`), database-level locks, and atomic float updates, we prevent double-spending or duplicate withdrawals during concurrent requests.

---

## 4. How to Run and Verify

### Prerequisites
- Python 3.8+
- `pip`

### Installation
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run automated test suite to verify implementation correctness:
   ```bash
   pytest -v
   ```

3. Start the FastAPI development server:
   ```bash
   uvicorn app.main:app --reload
   ```

4. Open the interactive documentation at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) to manually test the API endpoints.
