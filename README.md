# Tutorial CRM API

A small in-memory Python API for QA tutorials covering HTTP requests, request data, headers, query parameters, response codes, cookies, sessions, and bearer tokens. It is a local teaching app, not a production CRM or identity provider.

## Run the API

```powershell
py -m venv .venv or python3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/docs` for interactive API documentation. Data and demo credentials live in memory and reset when the server restarts.

## Import into Postman

Import `postman_collection.json`. The collection uses `http://127.0.0.1:8000` by default. The collection includes examples for each method, filtered GETs, request/response headers, JSON payloads, cookie sessions, and a mock client-credentials token flow. Postman keeps cookies automatically. Run **Create contact** before the PUT and DELETE requests; its test saves the returned ID. Run **Create cookie session** before **Check cookie session**, and run **Get demo bearer token** before the protected profile request.

## Contact endpoints

| Method | Endpoint | Behavior |
| --- | --- | --- |
| GET | `/contacts` | List contacts; filters: `status`, `company`, `search`; pagination: `limit`, `offset` |
| GET | `/contacts/{id}` | Fetch one contact |
| POST | `/contacts` | Create a contact; returns `201` |
| PUT | `/contacts/{id}` | Replace all contact fields; returns `200` |
| PATCH | `/contacts/{id}` | Update only supplied fields; returns `200` |
| DELETE | `/contacts/{id}` | Delete a contact; returns `204` |

Contact JSON fields: `first_name`, `last_name`, `email`, `company`, optional `phone`, and `status` (`lead`, `prospect`, or `customer`). Duplicate emails return `409`; missing records return `404`; invalid payloads return `422`.

Every response includes `X-API-Version`. The API echoes an incoming `X-Request-ID` header, or generates one when omitted. `X-Demo-Header` is accepted by `GET /contacts`. Try query strings such as `?status=lead&company=Northstar&search=Ava&limit=20&offset=0`.

## Cookie session demo

- `POST /session/login` with `{"username":"demo","password":"password"}` sets the `crm_session` HttpOnly cookie.
- `GET /session/me` requires that cookie and returns `401` when logged out.
- `DELETE /session/logout` invalidates the session and clears the cookie.

## Bearer token demo

- `POST /auth/token` with `{"client_id":"tutorial-client","client_secret":"tutorial-secret","grant_type":"client_credentials"}` returns a demo access token.
- `GET /auth/profile` accepts `Authorization: Bearer <access_token>` and returns `401` if the token is missing or unknown.

This token endpoint is a mock for practicing token extraction and bearer headers. It does not implement OAuth 2.0 security, expiry, scopes, refresh, or a standards-compliant authorization server. The sample credentials and tokens are not secure. Do not expose this tutorial app to the internet or use real personal data.
