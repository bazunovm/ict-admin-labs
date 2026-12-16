import os
import random
import uuid
from datetime import datetime, timezone

import requests
from fastapi import FastAPI, HTTPException, Query

app = FastAPI(
    title="Lab 4 Log Generator",
    description="Generates application logs and sends them to Elasticsearch",
    version="1.0.0",
)

ELASTICSEARCH_URL = os.getenv(
    "ELASTICSEARCH_URL",
    "http://elasticsearch-es-http:9200"
)

ELASTICSEARCH_INDEX = os.getenv(
    "ELASTICSEARCH_INDEX",
    "application-logs-write"
)

ELASTICSEARCH_USERNAME = os.getenv("ELASTICSEARCH_USERNAME", "")
ELASTICSEARCH_PASSWORD = os.getenv("ELASTICSEARCH_PASSWORD", "")
ELASTICSEARCH_CA_CERT = os.getenv("ELASTICSEARCH_CA_CERT", "")

SERVICES = [
    "auth-service",
    "payment-service",
    "order-service",
]

EVENTS = [
    {
        "level": "INFO",
        "message": "Request processed successfully",
        "service": "order-service",
    },
    {
        "level": "INFO",
        "message": "User authenticated successfully",
        "service": "auth-service",
    },
    {
        "level": "WARN",
        "message": "Database response time exceeded threshold",
        "service": "payment-service",
    },
    {
        "level": "ERROR",
        "message": "Database connection failed",
        "service": "payment-service",
    },
    {
        "level": "ERROR",
        "message": "Payment processing failed",
        "service": "payment-service",
    },
    {
        "level": "WARN",
        "message": "Request retry initiated",
        "service": "order-service",
    },
    {
        "level": "INFO",
        "message": "Order created successfully",
        "service": "order-service",
    },
    {
        "level": "ERROR",
        "message": "Authentication service timeout",
        "service": "auth-service",
    },
]


def generate_event(trace_id: str) -> dict:
    event = random.choice(EVENTS)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": event["level"],
        "service": event["service"],
        "message": event["message"],
        "trace_id": trace_id,
    }


def send_to_elasticsearch(events: list[dict]) -> int:
    lines = []

    for event in events:
        lines.append(
            '{"index":{}}'
        )
        lines.append(
            __import__("json").dumps(event)
        )

    payload = "\n".join(lines) + "\n"

    auth = None
    if ELASTICSEARCH_USERNAME:
        auth = (
            ELASTICSEARCH_USERNAME,
            ELASTICSEARCH_PASSWORD,
        )

    try:
        response = requests.post(
            f"{ELASTICSEARCH_URL}/{ELASTICSEARCH_INDEX}/_bulk",
            data=payload,
            headers={"Content-Type": "application/x-ndjson"},
            auth=auth,
            verify=ELASTICSEARCH_CA_CERT or True,
            timeout=15,
        )

        response.raise_for_status()
        result = response.json()

        if result.get("errors"):
            raise RuntimeError("Elasticsearch returned bulk indexing errors")

        return len(events)

    except (requests.RequestException, RuntimeError) as error:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to send logs to Elasticsearch: {error}",
        )


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "log-generator",
    }


@app.post("/generate")
def generate_logs(
    count: int = Query(default=30, ge=1, le=500)
):
    events = []

    while len(events) < count:
        trace_id = str(uuid.uuid4())

        events_in_request = random.randint(1, 3)

        for _ in range(events_in_request):
            if len(events) >= count:
                break

            events.append(generate_event(trace_id))

    indexed = send_to_elasticsearch(events)

    return {
        "status": "success",
        "generated": len(events),
        "indexed": indexed,
        "index": ELASTICSEARCH_INDEX,
        "levels": {
            level: sum(1 for event in events if event["level"] == level)
            for level in ["INFO", "WARN", "ERROR"]
        },
    }
