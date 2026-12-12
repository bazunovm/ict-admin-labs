import asyncio
import logging
import random
import time

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

from logging_config import setup_logging
from telemetry import get_tracer, setup_telemetry


# --------------------------------------------------
# Logging
# --------------------------------------------------

setup_logging()
logger = logging.getLogger("lab1.app")


# --------------------------------------------------
# Prometheus metrics
# --------------------------------------------------

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total number of HTTP requests",
    ["method", "endpoint", "status"],
)

HTTP_ERRORS = Counter(
    "http_errors_total",
    "Total number of HTTP 5xx responses",
    ["method", "endpoint"],
)

HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
)


# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

app = FastAPI(title="Lab 1 Observability Service")

setup_telemetry(app)
tracer = get_tracer()


# --------------------------------------------------
# Middleware: request metrics and logging
# --------------------------------------------------

@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    start_time = time.perf_counter()

    try:
        response = await call_next(request)
        status = response.status_code

    except Exception:
        status = 500

        HTTP_REQUESTS.labels(
            method=request.method,
            endpoint=request.url.path,
            status=str(status),
        ).inc()

        HTTP_ERRORS.labels(
            method=request.method,
            endpoint=request.url.path,
        ).inc()

        HTTP_DURATION.labels(
            method=request.method,
            endpoint=request.url.path,
        ).observe(time.perf_counter() - start_time)

        logger.exception(
            "Unhandled exception while processing request",
            extra={"path": request.url.path},
        )
        raise

    duration = time.perf_counter() - start_time

    HTTP_REQUESTS.labels(
        method=request.method,
        endpoint=request.url.path,
        status=str(status),
    ).inc()

    if status >= 500:
        HTTP_ERRORS.labels(
            method=request.method,
            endpoint=request.url.path,
        ).inc()

    HTTP_DURATION.labels(
        method=request.method,
        endpoint=request.url.path,
    ).observe(duration)

    logger.info(
        "HTTP request completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "duration_seconds": round(duration, 4),
        },
    )

    return response


# --------------------------------------------------
# Web interface
# --------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Lab 1 - Observability</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                background: #111827;
                color: white;
                display: flex;
                justify-content: center;
                align-items: center;
                min-height: 100vh;
                margin: 0;
            }
            .container {
                text-align: center;
                background: #1f2937;
                padding: 40px;
                border-radius: 16px;
                width: 420px;
            }
            button {
                display: block;
                width: 100%;
                padding: 15px;
                margin: 15px 0;
                border: none;
                border-radius: 8px;
                font-size: 16px;
                font-weight: bold;
                cursor: pointer;
            }
            .error { background: #ef4444; color: white; }
            .delay { background: #f59e0b; color: black; }
            .load { background: #10b981; color: white; }
            #result { margin-top: 20px; color: #d1d5db; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Observability Lab</h1>
            <p>Generate metrics, logs and traces</p>

            <button class="error" onclick="run('/error')">
                Cause an error
            </button>

            <button class="delay" onclick="run('/delay')">
                Cause a delay
            </button>

            <button class="load" onclick="run('/load')">
                Generate load
            </button>

            <div id="result">Ready</div>
        </div>

        <script>
            async function run(endpoint) {
                const result = document.getElementById("result");
                result.innerText = "Processing...";

                try {
                    const response = await fetch(endpoint);
                    const body = await response.text();

                    result.innerText =
                        "HTTP " + response.status + ": " + body;
                } catch (error) {
                    result.innerText = "Request failed: " + error;
                }
            }
        </script>
    </body>
    </html>
    """


# --------------------------------------------------
# Error endpoint
# --------------------------------------------------

@app.get("/error")
async def cause_error():
    logger.error("Intentional error triggered by user")

    span = trace.get_current_span()
    span.set_status(Status(StatusCode.ERROR, "Intentional test error"))
    span.record_exception(RuntimeError("Intentional test error"))

    return Response(
        content="Intentional HTTP 500 error",
        status_code=500,
    )


# --------------------------------------------------
# Delay endpoint
# --------------------------------------------------

@app.get("/delay")
async def cause_delay():
    delay = random.uniform(1, 3)

    with tracer.start_as_current_span("slow-dependency") as span:
        span.set_attribute("delay.seconds", delay)

        logger.info(
            "Slow dependency started",
            extra={"delay_seconds": round(delay, 2)},
        )

        await asyncio.sleep(delay)

        logger.info("Slow dependency completed")

    return {
        "message": "Delayed response",
        "delay_seconds": round(delay, 2),
    }


# --------------------------------------------------
# Work endpoint: target for load generation
# --------------------------------------------------

@app.get("/work")
async def work():
    await asyncio.sleep(0.05)
    return {"message": "Work completed"}


# --------------------------------------------------
# Load endpoint
# --------------------------------------------------

@app.get("/load")
async def generate_load():
    url = "http://127.0.0.1:8000/work"

    semaphore = asyncio.Semaphore(10)

    async with httpx.AsyncClient(timeout=10) as client:

        async def send_request():
            async with semaphore:
                response = await client.get(url)
                return response.status_code

        results = await asyncio.gather(
            *(send_request() for _ in range(40)),
            return_exceptions=True,
        )

    successful = sum(
        1 for result in results
        if result == 200
    )

    failed = len(results) - successful

    logger.info(
        "Load test completed",
        extra={
            "total_requests": len(results),
            "successful": successful,
            "failed": failed,
        },
    )

    return {
        "message": "Load generation completed",
        "total_requests": len(results),
        "successful": successful,
        "failed": failed,
    }


# --------------------------------------------------
# Prometheus metrics endpoint
# --------------------------------------------------

@app.get("/metrics")
async def metrics():
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


# --------------------------------------------------
# Health check
# --------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}
