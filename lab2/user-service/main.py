import os
import uuid
import json
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from aiokafka import AIOKafkaProducer

app = FastAPI()

KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "my-cluster-kafka-bootstrap.lab2.svc:9092"
)
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "orders")

producer = None


@app.on_event("startup")
async def startup():
    global producer
    producer = AIOKafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        value_serializer=lambda v: json.dumps(v).encode("utf-8")
    )
    await producer.start()


@app.on_event("shutdown")
async def shutdown():
    if producer:
        await producer.stop()


@app.get("/", response_class=HTMLResponse)
async def index():
    return """
    <html>
    <head>
        <title>User Service</title>
        <style>
            body { font-family: Arial; max-width: 700px; margin: 60px auto; }
            button { padding: 12px 24px; cursor: pointer; }
            pre { background: #eee; padding: 15px; white-space: pre-wrap; }
        </style>
    </head>
    <body>
        <h1>User Service</h1>
        <p>Create a new order and send it to Kafka.</p>
        <button onclick="createOrder()">Create order</button>
        <h3>Result:</h3>
        <pre id="result">Waiting for order...</pre>
        <script>
            async function createOrder() {
                const result = document.getElementById("result");
                result.textContent = "Sending...";
                try {
                    const response = await fetch("/orders", { method: "POST" });
                    const data = await response.json();
                    result.textContent = JSON.stringify(data, null, 2);
                } catch (error) {
                    result.textContent = error.toString();
                }
            }
        </script>
    </body>
    </html>
    """


@app.post("/orders")
async def create_order():
    order = {
        "order_id": str(uuid.uuid4()),
        "items": [
            {"name": "Laptop", "quantity": 1},
            {"name": "Mouse", "quantity": 2}
        ]
    }

    metadata = await producer.send_and_wait(KAFKA_TOPIC, order)

    return {
        "status": "sent",
        "order": order,
        "topic": metadata.topic,
        "partition": metadata.partition,
        "offset": metadata.offset
    }
