**Release Report – bazunovm/ict‑admin‑labs**  
**From tag v1.1.0 → tag v1.2.0**

---

## 1. Release overview  
| Item | Value |
|------|-------|
| Repository | `bazunovm/ict-admin-labs` |
| Base reference | `v1.1.0` (SHA b4783ab4ae311bf59108321217719c383f5a05b6) |
| Target reference | `v1.2.0` (SHA f926197c4b7a2dba9ead365e98315b829467071b) |
| Tag list evidence | GitHub API returned both tags (`v1.1.0`, `v1.2.0`). |
| Source files inspected | `main.py` (base and target code provided in the prompt). |
| Release date (estimated) | Unknown – not available in the data set. |

---

## 2. Changes by category  

| Category | Description | Evidence |
|----------|-------------|----------|
| **API endpoints** | Added `/health` GET; `/tasks` now requires `Authorization: Bearer <token>` header. | Target source code: `@app.get("/health")`; `@app.get("/tasks")` with `Depends(security)` |
| **Response contract** | `/tasks` changed from returning a list of task objects to an object `{items: [...], count: <int>}`. | Target source code: `return {"items": tasks, "count": len(tasks)}` |
| **Root endpoint** | `/` still exists but now returns `"version": "1.2.0"` instead of `"1.1.0"`. | Target source code: `return {"service": "task-api", "version": "1.2.0"}` |
| **Authentication** | Introduced `HTTPBearer` security; checks token via `secrets.compare_digest`. | Target source code: `security = HTTPBearer()` and `credentials: HTTPAuthorizationCredentials = Depends(security)` |
| **Configuration** | New env var `API_TOKEN` (defaults to `"dev-token"`). | Target source code: `API_TOKEN = os.getenv("API_TOKEN", "dev-token")` |
| **Imports / dependencies** | Added imports: `os`, `secrets`, `Depends`, `HTTPException`, `status`, `HTTPAuthorizationCredentials`, `HTTPBearer`. | Target source code header |
| **No other functional changes** | No database migrations, no new external integrations. | Source code diff shows no other modules referenced. |

---

## 3. Breaking changes & compatibility impact  

| Issue | Impact | Severity | Confirmation |
|-------|--------|----------|--------------|
| **Authentication required on `/tasks`** | Existing clients calling `/tasks` without a bearer token will receive `401 Unauthorized`. | HIGH | Confirmed – target code explicitly checks credentials. |
| **Response format change on `/tasks`** | Clients parsing the old array will fail or mis‑interpret the new object. | HIGH | Confirmed – target code returns object with `items` and `count`. |
| **Default token value** | If `API_TOKEN` is not set, the service will accept `"dev-token"` which is insecure for production. | MEDIUM | Confirmed – default value hard‑coded. |
| **New `/health` endpoint** | No breaking impact; purely additive. | LOW | Confirmed – new endpoint added. |

---

## 4. Security considerations  

| Area | Observation | Risk | Mitigation |
|------|-------------|------|------------|
| **Token handling** | Uses `secrets.compare_digest` for constant‑time comparison – good practice. | None | Ensure `API_TOKEN` is set to a strong value in production. |
| **Default token** | `"dev-token"` is weak and may be used unintentionally. | MEDIUM | Require `API_TOKEN` to be set via environment; document that the default is for local dev only. |
| **HTTPS requirement** | Not enforced by the code – assumed handled by deployment. | UNKNOWN | Verify TLS termination upstream. |
| **No rate limiting** | No built‑in protection against brute‑force. | LOW | Consider adding rate limiting if exposed publicly. |

---

## 5. Operational risks  

| Risk | Evidence | Severity | Mitigation |
|------|----------|----------|------------|
| **Clients must update to provide bearer token** | API contract change. | HIGH | Communicate change to all consumers; provide migration guide. |
| **Clients must adjust to new response format** | API contract change. | HIGH | Provide example payload and update SDKs. |
| **Production must set `API_TOKEN`** | Default token insecure. | MEDIUM | Enforce env var in deployment scripts; add validation on startup. |
| **Deployment must expose `/health`** | New endpoint. | LOW | Update monitoring to hit `/health`. |
| **No CI/CD results** | Not available. | UNKNOWN | Run full test suite before release. |

---

## 6. Migration & deployment considerations  

| Item | Status | Evidence | Notes |
|------|--------|----------|-------|
| **Set `API_TOKEN` env var** | PENDING | No evidence of existing deployment config. | Required for secure operation. |
| **Update client code** | PENDING | No client code available. | Must be coordinated