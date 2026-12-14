import os
import asyncio
import json
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from aiokafka import AIOKafkaConsumer


KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "my-cluster-kafka-bootstrap.lab2.svc:9092"
)
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "orders")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "picker-group")
INSTANCE_NAME = os.getenv("INSTANCE_NAME", os.getenv("HOSTNAME", "picker-unknown"))

consumer = None
consumer_task = None
events = []


async def consume_orders():
    global consumer

    consumer = AIOKafkaConsumer(
        KAFKA_TOPIC,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        group_id=KAFKA_GROUP_ID,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        value_deserializer=lambda v: json.loads(v.decode("utf-8"))
    )

    await consumer.start()
    print(f"{INSTANCE_NAME}: Kafka consumer started")

    try:
        async for message in consumer:
            order = message.value

            print(
                f"Received order {order['order_id']} "
                f"from partition={message.partition}, offset={message.offset}"
            )

            await asyncio.sleep(3)

            event = {
                "order_id": order["order_id"],
                "items": order["items"],
                "partition": message.partition,
                "offset": message.offset,
                "instance": INSTANCE_NAME,
                "processed_at": datetime.now(timezone.utc).isoformat()
            }

            events.insert(0, event)
            del events[50:]

            await consumer.commit()

            print(f"{INSTANCE_NAME}: order {order['order_id']} processed")

    finally:
        await consumer.stop()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_task

    consumer_task = asyncio.create_task(consume_orders())

    yield

    if consumer_task:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass


app = FastAPI(lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def index():
    return """
    <html>
    <head>
        <title>Picker Service</title>
        <style>
            body { font-family: Arial; max-width: 900px; margin: 40px auto; }
            .event { background: #eee; padding: 15px; margin: 12px 0; border-radius: 6px; }
            pre { white-space: pre-wrap; }
        </style>
    </head>
    <body>
        <h1>Picker Service</h1>
        <p>Kafka Consumer Group: picker-group</p>
        <p>Instance: <span id="instance">Loading...</span></p>
        <h2>Processed orders</h2>
        <div id="events">Waiting for orders...</div>

        <script>
            async function refresh() {
                const response = await fetch('/events');
                const data = await response.json();

                document.getElementById('instance').textContent = data.instance;

                const container = document.getElementById('events');

                if (data.events.length === 0) {
                    container.textContent = 'No orders processed yet';
                    return;
                }

                container.innerHTML = data.events.map(event => `
                    <div class="event">
                        <b>Order:</b> ${event.order_id}<br>
                        <b>Partition:</b> ${event.partition}<br>
                        <b>Offset:</b> ${event.offset}<br>
                        <b>Instance:</b> ${event.instance}<br>
                        <b>Processed at:</b> ${event.processed_at}<br>
                        <pre>${JSON.stringify(event.items, null, 2)}</pre>
                    </div>
                `).join('');
            }

            refresh();
            setInterval(refresh, 2000);
        </script>
    </body>
    </html>
    """


@app.get("/events")
async def get_events():
    return {
        "instance": INSTANCE_NAME,
        "events": events
    }


@app.get("/health")
async def health():
    return {"status": "ok", "instance": INSTANCE_NAME}
