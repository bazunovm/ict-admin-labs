# Task API

Internal REST API for managing engineering tasks.

## Version

1.1.0

## Run locally

    cd task-api
    pip install -r requirements.txt
    uvicorn main:app --host 0.0.0.0 --port 8000

## Endpoints

- `GET /` — service information.
- `GET /tasks` — list tasks.

## Configuration

The service currently uses an in-memory task list.
