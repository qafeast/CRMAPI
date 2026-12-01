"""In-memory CRM API for HTTP and API testing tutorials."""

from itertools import count
from secrets import token_urlsafe
from threading import Lock

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, model_validator

app = FastAPI(title="Tutorial CRM API", version="2.0.0")
lock = Lock()
ids = count(4)
contacts: dict[int, "Contact"] = {}
sessions: set[str] = set()
access_tokens: set[str] = set()
bearer = HTTPBearer(auto_error=False)


class ContactFields(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    company: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    status: str = Field(default="lead", pattern="^(lead|prospect|customer)$")


class ContactInput(ContactFields):
    pass


class ContactPatch(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    email: EmailStr | None = None
    company: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, pattern="^(lead|prospect|customer)$")

    @model_validator(mode="after")
    def require_a_change(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        if any(value is None for key, value in self.model_dump(exclude_unset=True).items() if key != "phone"):
            raise ValueError("Only phone can be cleared with null")
        return self


class Contact(ContactFields):
    id: int


class DemoCredentials(BaseModel):
    username: str
    password: str


class OAuthDemoCredentials(BaseModel):
    client_id: str
    client_secret: str
    grant_type: str = "client_credentials"


contacts.update({
    1: Contact(id=1, first_name="Ava", last_name="Patel", email="ava@example.com", company="Northstar Labs", phone="+1-555-0101", status="lead"),
    2: Contact(id=2, first_name="Noah", last_name="Kim", email="noah@example.com", company="Brightside", phone="+1-555-0102", status="prospect"),
    3: Contact(id=3, first_name="Mia", last_name="Garcia", email="mia@example.com", company="Cedar Works", phone="+1-555-0103", status="customer"),
})


@app.middleware("http")
async def tutorial_headers(request: Request, call_next):
    """Echo a caller-supplied request ID and show response headers in examples."""
    request_id = request.headers.get("x-request-id", token_urlsafe(8))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-API-Version"] = app.version
    return response


def _check_unique_email(email: str, except_id: int | None = None) -> None:
    if any(c.id != except_id and c.email.casefold() == email.casefold() for c in contacts.values()):
        raise HTTPException(status_code=409, detail="A contact with this email already exists")


def _authorized(credentials: HTTPAuthorizationCredentials | None) -> bool:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return False
    with lock:
        return credentials.credentials in access_tokens


@app.get("/health")
def health():
    return {"status": "ok", "api_version": app.version}


@app.get("/contacts", response_model=list[Contact])
def list_contacts(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(lead|prospect|customer)$"),
    company: str | None = None,
    search: str | None = Query(default=None, min_length=1),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    x_demo_header: str | None = Header(default=None),
):
    """List contacts with filters/pagination. X-Demo-Header is accepted for header demos."""
    with lock:
        results = sorted(contacts.values(), key=lambda c: c.id)
        if status_filter:
            results = [c for c in results if c.status == status_filter]
        if company:
            results = [c for c in results if company.casefold() in c.company.casefold()]
        if search:
            term = search.casefold()
            results = [c for c in results if term in f"{c.first_name} {c.last_name} {c.email} {c.company}".casefold()]
        return results[offset : offset + limit]


@app.get("/contacts/{contact_id}", response_model=Contact)
def get_contact(contact_id: int):
    with lock:
        contact = contacts.get(contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


@app.post("/contacts", response_model=Contact, status_code=status.HTTP_201_CREATED)
def create_contact(payload: ContactInput):
    with lock:
        _check_unique_email(str(payload.email))
        contact = Contact(id=next(ids), **payload.model_dump())
        contacts[contact.id] = contact
    return contact


@app.put("/contacts/{contact_id}", response_model=Contact)
def replace_contact(contact_id: int, payload: ContactInput):
    with lock:
        if contact_id not in contacts:
            raise HTTPException(status_code=404, detail="Contact not found")
        _check_unique_email(str(payload.email), except_id=contact_id)
        contact = Contact(id=contact_id, **payload.model_dump())
        contacts[contact_id] = contact
    return contact


@app.patch("/contacts/{contact_id}", response_model=Contact)
def patch_contact(contact_id: int, payload: ContactPatch):
    with lock:
        current = contacts.get(contact_id)
        if current is None:
            raise HTTPException(status_code=404, detail="Contact not found")
        changes = payload.model_dump(exclude_unset=True)
        if changes.get("email") is not None:
            _check_unique_email(str(changes["email"]), except_id=contact_id)
        updated = current.model_copy(update=changes)
        contacts[contact_id] = updated
    return updated


@app.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(contact_id: int):
    with lock:
        if contacts.pop(contact_id, None) is None:
            raise HTTPException(status_code=404, detail="Contact not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/session/login")
def session_login(credentials: DemoCredentials, response: Response):
    """Demo cookie session. Credentials are tutorial-only: demo / password."""
    if (credentials.username, credentials.password) != ("demo", "password"):
        raise HTTPException(status_code=401, detail="Invalid demo credentials")
    session_id = token_urlsafe(24)
    with lock:
        sessions.add(session_id)
    response.set_cookie("crm_session", session_id, httponly=True, samesite="lax", max_age=3600)
    return {"message": "Session created", "expires_in": 3600}


@app.get("/session/me")
def session_me(request: Request):
    session_id = request.cookies.get("crm_session")
    with lock:
        valid = session_id in sessions if session_id else False
    if not valid:
        raise HTTPException(status_code=401, detail="Login required")
    return {"username": "demo", "session": "active"}


@app.delete("/session/logout", status_code=status.HTTP_204_NO_CONTENT)
def session_logout(request: Request, response: Response):
    session_id = request.cookies.get("crm_session")
    with lock:
        if session_id:
            sessions.discard(session_id)
    response.delete_cookie("crm_session")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@app.post("/auth/token")
def issue_demo_token(credentials: OAuthDemoCredentials):
    """Mock client-credentials token endpoint for OAuth flow tutorials only."""
    if credentials.grant_type != "client_credentials":
        raise HTTPException(status_code=400, detail="Only client_credentials grant is supported in this demo")
    if (credentials.client_id, credentials.client_secret) != ("tutorial-client", "tutorial-secret"):
        raise HTTPException(status_code=401, detail="Invalid demo client credentials")
    access_token = token_urlsafe(32)
    with lock:
        access_tokens.add(access_token)
    return {"access_token": access_token, "token_type": "Bearer", "expires_in": 3600, "scope": "contacts:read"}


@app.get("/auth/profile")
def token_profile(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    """Protected demo resource. Pass Authorization: Bearer <access_token>."""
    if not _authorized(credentials):
        raise HTTPException(status_code=401, detail="Valid bearer token required")
    return {"client_id": "tutorial-client", "authenticated": True}
