from fastapi import FastAPI, Header, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Optional
import time

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TOTAL_ORDERS = 40
RATE_LIMIT = 19
WINDOW = 10

# Fixed catalog of orders 1..40
orders = [{"id": i} for i in range(1, TOTAL_ORDERS + 1)]

# Idempotency storage
idempotency_store = {}
order_counter = 1

# Rate limiting storage
client_requests = {}


@app.get("/")
def home():
    return {"message": "Orders API"}


def check_rate_limit(client_id: str):
    now = time.time()

    if client_id not in client_requests:
        client_requests[client_id] = []

    client_requests[client_id] = [
        t for t in client_requests[client_id]
        if now - t < WINDOW
    ]

    if len(client_requests[client_id]) >= RATE_LIMIT:
        oldest = min(client_requests[client_id])
        retry_after = max(1, int(WINDOW - (now - oldest)))

        response = JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded"}
        )

        response.headers["Retry-After"] = str(retry_after)

        return response

    client_requests[client_id].append(now)
    return None


@app.post("/orders", status_code=201)
def create_order(
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    x_client_id: Optional[str] = Header("default", alias="X-Client-Id")
):
    global order_counter

    rate_limit_response = check_rate_limit(x_client_id)

    if rate_limit_response:
        return rate_limit_response

    if idempotency_key in idempotency_store:
        response.status_code = 200
        return idempotency_store[idempotency_key]

    order = {
        "id": f"order_{order_counter}"
    }

    order_counter += 1

    idempotency_store[idempotency_key] = order

    return order


@app.get("/orders")
def list_orders(
    limit: int = 10,
    cursor: Optional[str] = None,
    x_client_id: Optional[str] = Header("default", alias="X-Client-Id")
):
    rate_limit_response = check_rate_limit(x_client_id)

    if rate_limit_response:
        return rate_limit_response

    start = int(cursor) if cursor else 0

    items = orders[start:start + limit]

    next_cursor = None

    if start + limit < len(orders):
        next_cursor = str(start + limit)

    return {
        "items": items,
        "next_cursor": next_cursor
    }