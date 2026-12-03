from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from . import models, schemas, service
from .config import settings
from .db import Base, SessionLocal, engine, get_db

ACCOUNT_ID = 1
TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"


def _seed_account(db: Session) -> None:
    if db.get(models.Account, ACCOUNT_ID) is None:
        db.add(models.Account(id=ACCOUNT_ID))
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        _seed_account(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_title, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@app.get("/health")
def health():
    return {"status": "ok"}


def _to_out(db: Session, t: models.Transaction) -> schemas.TransactionOut:
    
    return schemas.TransactionOut(
        id=t.id,
        amount=t.amount,
        label=t.label,
        reference=t.reference,
        type=t.type,
        created_at=t.created_at,
        pending=service.is_pending_unsettled(db, t),
    )


def _get_state(db: Session) -> schemas.AccountState:
    state = service.get_account_state(db, ACCOUNT_ID)
    return schemas.AccountState(
        balance=state["balance"],
        available_balance=state["available_balance"],
        transactions=[_to_out(db, t) for t in state["transactions"]],
    )


# --- JSON API (FR1-FR5) -----------------------------------------------------


@app.get("/account", response_model=schemas.AccountState)
def read_account(db: Session = Depends(get_db)):
    return _get_state(db)


@app.post("/transactions", response_model=schemas.TransactionOut)
def create_transaction(payload: schemas.TransactionCreate, db: Session = Depends(get_db)):
    try:
        t = service.add_transaction(
            db,
            account_id=ACCOUNT_ID,
            amount=payload.amount,
            label=payload.label,
            reference=payload.reference,
            type_=payload.type,
        )
    except service.InsufficientBalanceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_out(db, t)


# --- HTML screen (FR6-FR7) ---------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index(request: Request, error: Optional[str] = None, db: Session = Depends(get_db)):
    state = _get_state(db)
    return templates.TemplateResponse(
        request,
        "index.html",
        {"state": state, "error": error, "types": [t.value for t in models.TransactionType]},
    )


@app.post("/ui/transactions")
def create_transaction_form(
    amount: Decimal = Form(...),
    label: str = Form(...),
    reference: str = Form(...),
    type: models.TransactionType = Form(...),
    db: Session = Depends(get_db),
):
    try:
        amount = schemas.reject_sub_cent_precision(amount)
        service.add_transaction(
            db,
            account_id=ACCOUNT_ID,
            amount=amount,
            label=label,
            reference=reference,
            type_=type,
        )
    except (service.InsufficientBalanceError, ValueError) as exc:
        # The message can contain spaces and punctuation; it must be
        # URL-encoded before it's placed into a redirect URL, or the
        # Location header becomes malformed.
        return RedirectResponse(url=f"/?error={quote(str(exc))}", status_code=303)
    return RedirectResponse(url="/", status_code=303)
