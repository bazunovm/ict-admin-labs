import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field


app = FastAPI(title="PostgreSQL Replication Lab")

DB_NAME = os.getenv("DB_NAME", "labdb")
DB_USER = os.getenv("DB_USER", "labuser")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_PORT = int(os.getenv("DB_PORT", "5432"))

PRIMARY_DB_HOST = os.getenv("PRIMARY_DB_HOST", "")
REPLICA_DB_HOST = os.getenv("REPLICA_DB_HOST", "")


@contextmanager
def get_connection(host):
    conn = psycopg.connect(
        host=host,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        connect_timeout=3,
        row_factory=dict_row,
    )
    try:
        yield conn
    finally:
        conn.close()


class RecordInput(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class LoadInput(BaseModel):
    count: int = Field(default=1000, ge=1, le=10000)


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(PAGE)


@app.get("/health")
def health():
    result = {}

    for name, host in [
        ("primary", PRIMARY_DB_HOST),
        ("replica", REPLICA_DB_HOST),
    ]:
        try:
            with get_connection(host) as conn:
                row = conn.execute(
                    "SELECT pg_is_in_recovery() AS is_replica"
                ).fetchone()

            result[name] = {
                "status": "connected",
                "role": "standby" if row["is_replica"] else "primary",
            }
        except Exception as exc:
            result[name] = {
                "status": "unavailable",
                "error": str(exc),
            }

    return result


@app.post("/records")
def create_record(data: RecordInput):
    try:
        with get_connection(PRIMARY_DB_HOST) as conn:
            row = conn.execute(
                """
                INSERT INTO replication_test (message)
                VALUES (%s)
                RETURNING id, message, created_at
                """,
                (data.message,),
            ).fetchone()
            conn.commit()

        return {"source": "primary", "record": row}

    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/records")
def get_records():
    try:
        with get_connection(REPLICA_DB_HOST) as conn:
            rows = conn.execute(
                """
                SELECT id, message, created_at
                FROM replication_test
                ORDER BY id DESC
                LIMIT 100
                """
            ).fetchall()

        return {"source": "replica", "records": rows}

    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/load")
def generate_load(data: LoadInput):
    try:
        with get_connection(PRIMARY_DB_HOST) as conn:
            conn.execute(
                """
                INSERT INTO replication_test (message)
                SELECT 'Load test #' || generate_series
                FROM generate_series(1, %s)
                """,
                (data.count,),
            )
            conn.commit()

        return {
            "status": "success",
            "inserted": data.count,
            "target": "primary",
        }

    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PostgreSQL Replication Lab</title>
<style>
* { box-sizing: border-box; }

body {
    margin: 0;
    background: #0b1120;
    color: #e5e7eb;
    font-family: Inter, system-ui, sans-serif;
}

.container {
    max-width: 1100px;
    margin: 0 auto;
    padding: 40px 24px;
}

header { margin-bottom: 32px; }

h1 {
    font-size: 30px;
    margin: 0 0 8px;
    color: #f8fafc;
}

.subtitle { color: #94a3b8; }

.grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 16px;
    margin-bottom: 24px;
}

.card {
    background: #151f32;
    border: 1px solid #263449;
    border-radius: 12px;
    padding: 22px;
}

.card h2 {
    font-size: 14px;
    color: #94a3b8;
    font-weight: 500;
    margin: 0 0 12px;
}

.status {
    font-size: 21px;
    font-weight: 650;
}

.primary { color: #60a5fa; }
.replica { color: #a78bfa; }
.muted { color: #94a3b8; font-size: 13px; }

.section-title {
    font-size: 18px;
    margin: 0 0 16px;
}

input {
    width: 100%;
    padding: 12px 14px;
    border: 1px solid #334155;
    border-radius: 8px;
    background: #0f172a;
    color: #f8fafc;
    outline: none;
    margin-bottom: 12px;
}

input:focus { border-color: #3b82f6; }

button {
    border: 0;
    border-radius: 8px;
    padding: 11px 16px;
    font-weight: 600;
    cursor: pointer;
    background: #2563eb;
    color: white;
}

button:hover { background: #1d4ed8; }
button.secondary { background: #334155; }
button.secondary:hover { background: #475569; }

.actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}

.table-wrap { overflow-x: auto; }

table {
    width: 100%;
    border-collapse: collapse;
    font-size: 14px;
}

th, td {
    padding: 13px 12px;
    text-align: left;
    border-bottom: 1px solid #263449;
}

th { color: #94a3b8; font-weight: 500; }
td { color: #e2e8f0; }

.message {
    margin-top: 14px;
    color: #93c5fd;
    min-height: 20px;
    font-size: 14px;
}

.badge {
    display: inline-block;
    background: #123b2b;
    color: #4ade80;
    border-radius: 20px;
    padding: 4px 9px;
    font-size: 12px;
}

footer {
    color: #64748b;
    font-size: 12px;
    margin-top: 24px;
}

@media (max-width: 600px) {
    .container { padding: 24px 16px; }
    h1 { font-size: 24px; }
}
</style>
</head>
<body>
<div class="container">
    <header>
        <h1>PostgreSQL Replication Lab</h1>
        <div class="subtitle">
            Primary / Standby architecture · Streaming Replication
        </div>
    </header>

    <div class="grid">
        <div class="card">
            <h2>PRIMARY DATABASE</h2>
            <div class="status primary" id="primary-status">Checking...</div>
            <p class="muted">Writes · INSERT / UPDATE / DELETE</p>
        </div>

        <div class="card">
            <h2>STANDBY DATABASE</h2>
            <div class="status replica" id="replica-status">Checking...</div>
            <p class="muted">Reads · SELECT</p>
        </div>
    </div>

    <div class="card" style="margin-bottom: 20px">
        <h2 class="section-title">Create a record</h2>
        <input id="message" maxlength="500"
               placeholder="Enter a message...">
        <button onclick="createRecord()">Create record</button>
        <div class="message" id="create-result"></div>
        <p class="muted">The record will be written to Primary.</p>
    </div>

    <div class="card" style="margin-bottom: 20px">
        <h2 class="section-title">Load generator</h2>
        <input id="load-count" type="number" min="1" max="10000"
               value="1000">
        <div class="actions">
            <button onclick="generateLoad()">Pour in load</button>
            <button class="secondary" onclick="loadRecords()">
                Refresh records
            </button>
        </div>
        <div class="message" id="load-result"></div>
        <p class="muted">Bulk inserts are sent to Primary.</p>
    </div>

    <div class="card">
        <h2 class="section-title">
            Records <span class="badge">Read from Standby</span>
        </h2>
        <div class="table-wrap">
            <table>
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Message</th>
                        <th>Created at</th>
                    </tr>
                </thead>
                <tbody id="records">
                    <tr><td colspan="3">Loading...</td></tr>
                </tbody>
            </table>
        </div>
    </div>

    <footer>
        DevOps Lab 3 · PostgreSQL Streaming Replication
    </footer>
</div>

<script>
async function refreshHealth() {
    try {
        const response = await fetch('/health');
        const data = await response.json();

        document.getElementById('primary-status').textContent =
            data.primary.status === 'connected'
            ? '● Connected' : '● Unavailable';

        document.getElementById('replica-status').textContent =
            data.replica.status === 'connected'
            ? '● Connected' : '● Unavailable';
    } catch (error) {
        document.getElementById('primary-status').textContent =
            '● Unavailable';
        document.getElementById('replica-status').textContent =
            '● Unavailable';
    }
}

async function createRecord() {
    const message = document.getElementById('message').value.trim();
    const result = document.getElementById('create-result');

    if (!message) {
        result.textContent = 'Enter a message first.';
        return;
    }

    try {
        const response = await fetch('/records', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({message})
        });

        const data = await response.json();

        if (!response.ok) throw new Error(data.detail || 'Request failed');

        result.textContent =
            'Record #' + data.record.id + ' created on Primary.';
        document.getElementById('message').value = '';

        setTimeout(loadRecords, 500);
    } catch (error) {
        result.textContent = 'Error: ' + error.message;
    }
}

async function generateLoad() {
    const count = Number(document.getElementById('load-count').value);
    const result = document.getElementById('load-result');

    try {
        const response = await fetch('/load', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({count})
        });

        const data = await response.json();

        if (!response.ok) throw new Error(data.detail || 'Request failed');

        result.textContent =
            data.inserted + ' records inserted into Primary.';
        setTimeout(loadRecords, 1000);
    } catch (error) {
        result.textContent = 'Error: ' + error.message;
    }
}

async function loadRecords() {
    const tbody = document.getElementById('records');

    try {
        const response = await fetch('/records');
        const data = await response.json();

        if (!response.ok) throw new Error(data.detail || 'Request failed');

        tbody.replaceChildren();

        for (const record of data.records) {
            const tr = document.createElement('tr');

            for (const value of [
                record.id,
                record.message,
                new Date(record.created_at).toLocaleString()
            ]) {
                const td = document.createElement('td');
                td.textContent = value;
                tr.appendChild(td);
            }

            tbody.appendChild(tr);
        }

        if (data.records.length === 0) {
            tbody.innerHTML =
                '<tr><td colspan="3">No records yet</td></tr>';
        }
    } catch (error) {
        tbody.innerHTML =
            '<tr><td colspan="3">Error: ' + error.message + '</td></tr>';
    }
}

refreshHealth();
loadRecords();
setInterval(refreshHealth, 10000);
</script>
</body>
</html>
"""
