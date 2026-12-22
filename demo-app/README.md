# Task API

Internal REST API for managing engineering tasks.

## Version

1.2.0

## Run locally

    cd task-api
    pip install -r requirements.txt
    export API_TOKEN=dev-token
    uvicorn main:app --host 0.0.0.0 --port 8000

## Endpoints

- `GET /` — service information.
- `GET /health` — health check.
- `GET /tasks` — list tasks (requires Bearer token).

## Authentication

The `/tasks` endpoint requires an HTTP Bearer token.

Configure the token using the `API_TOKEN` environment variable.
The default development token is `dev-token`.

## API response changes

The `/tasks` endpoint now returns an object containing `items` and `count`
instead of returning a plain JSON array.

This is a breaking change for clients expecting the previous response format.

## Configuration

The service currently uses an in-memory task list.
