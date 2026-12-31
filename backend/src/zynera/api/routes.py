"""REST API routes for the Zynera simulation & owner-in-the-loop control room."""
import uuid
from pydantic import BaseModel, ConfigDict, Field
from zynera.sim.ledger import Ledger
from typing import Literal

import csv
import io
from fastapi import APIRouter, File, HTTPException, UploadFile
from zynera.config_loader import load_config
from zynera.schemas.guardrails import GuardrailConfig

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from zynera.agents.graph import reset_simulation, resolve_approval, run_next_tick
from zynera.db import ZyneraDB

router = APIRouter(prefix="/api")
_db = ZyneraDB()

SCENARIOS = [
    {"id": "heatwave", "name": "Summer Heatwave"},
    {"id": "cost_spike", "name": "Wholesale Cost Spike"},
    {"id": "expiry_evening", "name": "Evening Expiry Clearance"},
    {"id": "winter_chill", "name": "Winter Chill"},
]


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: Literal["heatwave", "cost_spike", "expiry_evening", "winter_chill"] = "heatwave"


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/scenarios")
def list_scenarios():
    return {"scenarios": SCENARIOS}


@router.post("/sim/reset")
def api_reset(body: ResetRequest):
    try:
        state = reset_simulation(_db, body.scenario_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "state": state,
        "approvals": _db.list_approvals(),
        "audit_logs": _db.list_audit_logs(),
    }


@router.post("/sim/step")
def api_step():
    state = run_next_tick(_db)
    return {
        "state": state,
        "approvals": _db.list_approvals(),
        "audit_logs": _db.list_audit_logs(),
    }


@router.get("/state")
def api_get_state():
    loaded = _db.load_state()
    if loaded is None:
        state = reset_simulation(_db, "heatwave")
    else:
        _, state = loaded
    return {
        "state": state,
        "approvals": _db.list_approvals(),
        "audit_logs": _db.list_audit_logs(),
    }


@router.get("/approvals")
def api_list_approvals(status: str | None = None):
    return {"approvals": _db.list_approvals(status=status)}


@router.post("/approvals/{approval_id}")
def api_resolve_approval(approval_id: int, body: ApprovalDecisionRequest):
    try:
        updated = resolve_approval(_db, approval_id, body.decision)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    loaded = _db.load_state()
    state = loaded[1] if loaded is not None else None
    return {
        "approval": updated,
        "state": state,
        "approvals": _db.list_approvals(),
        "audit_logs": _db.list_audit_logs(),
    }

class BillingCartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_id: str = Field(min_length=1)
    quantity: int = Field(gt=0)


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[BillingCartItem] = Field(min_length=1)
    customer_note: str = Field(default="")


@router.get("/invoices")
def api_list_invoices(limit: int = 25):
    return {"invoices": _db.list_invoices(limit=limit)}


@router.post("/billing/checkout")
def api_checkout(body: CheckoutRequest):
    loaded = _db.load_state()
    if loaded is None:
        state = reset_simulation(_db, "heatwave")
        scenario_id = "heatwave"
    else:
        scenario_id, state = loaded

    sku_map = {s["sku_id"]: s for s in state["skus"]}
    invoice_items = []

    # Validate stock for every line item before mutating anything.
    for cart_item in body.items:
        sku = sku_map.get(cart_item.sku_id)
        if sku is None:
            raise HTTPException(status_code=404, detail=f"SKU '{cart_item.sku_id}' not found.")
        if sku["current_inventory"] < cart_item.quantity:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Insufficient stock for {sku['name']}: "
                    f"requested {cart_item.quantity}, available {sku['current_inventory']}."
                ),
            )

    # Deduct inventory and build itemized bill lines.
    for cart_item in body.items:
        sku = sku_map[cart_item.sku_id]
        sku["current_inventory"] -= cart_item.quantity
        unit_price = float(sku["current_price"])
        unit_cost = float(sku["unit_cost"])
        invoice_items.append(
            {
                "sku_id": sku["sku_id"],
                "sku_name": sku["name"],
                "quantity": cart_item.quantity,
                "unit_price": unit_price,
                "unit_cost": unit_cost,
                "line_revenue": round(cart_item.quantity * unit_price, 2),
                "line_cogs": round(cart_item.quantity * unit_cost, 2),
            }
        )

    invoice_number = f"INV-{uuid.uuid4().hex[:6].upper()}"
    invoice = _db.create_invoice(
        invoice_number=invoice_number,
        items=invoice_items,
        customer_note=body.customer_note.strip(),
    )

    # Update live ledger revenue, COGS, and cash.
    ledger = Ledger.model_validate(state["ledger"])
    ledger.total_revenue = round(ledger.total_revenue + invoice["total_revenue"], 2)
    ledger.total_cogs = round(ledger.total_cogs + invoice["total_cogs"], 2)
    ledger.cash = round(ledger.cash + invoice["total_revenue"], 2)
    state["ledger"] = ledger.model_dump()

    _db.save_state(scenario_id, state)
    _db.log_audit(
        tick=state["clock"]["tick"],
        category="pos_billing",
        sku_id=", ".join(i["sku_id"] for i in invoice_items),
        verdict="auto",
        message=(
            f"Bill {invoice_number} completed: {invoice['item_count']} unit(s) sold, "
            f"Revenue {state['store']['currency']} {invoice['total_revenue']:.2f}, "
            f"Profit {state['store']['currency']} {invoice['total_profit']:.2f}."
        ),
        details={"invoice_number": invoice_number, "items": invoice_items},
    )

    return {
        "invoice": invoice,
        "state": state,
        "invoices": _db.list_invoices(),
        "approvals": _db.list_approvals(),
        "audit_logs": _db.list_audit_logs(),
    }

class ProductUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    unit_cost: float = Field(gt=0)
    current_price: float = Field(gt=0)
    mrp: float | None = Field(default=None, gt=0)
    base_daily_velocity: float = Field(ge=0)
    current_inventory: int = Field(ge=0)
    storage_capacity: int = Field(gt=0)
    safety_stock: float = Field(ge=0)
    shelf_life_days: float | None = Field(default=None, gt=0)
    days_to_expiry: float | None = Field(default=None, gt=0)


class OwnerSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_name: str = Field(min_length=1)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    min_margin_pct: float = Field(ge=0, lt=100)
    max_auto_price_swing_pct: float = Field(gt=0, le=100)
    max_price_increase_hard_cap_pct: float = Field(gt=0)
    clearance_min_price_pct_of_cost: float = Field(gt=0, le=100)
    auto_po_budget_cap: float = Field(gt=0)


@router.get("/products")
def api_list_products():
    loaded = _db.load_state()
    if loaded is None:
        state = reset_simulation(_db, "heatwave")
    else:
        _, state = loaded
    return {"products": state["skus"]}


@router.post("/products")
def api_upsert_product(body: ProductUpsertRequest):
    loaded = _db.load_state()
    if loaded is None:
        state = reset_simulation(_db, "heatwave")
        scenario_id = "heatwave"
    else:
        scenario_id, state = loaded

    if body.mrp is not None and body.current_price > body.mrp:
        raise HTTPException(
            status_code=400,
            detail=f"Selling price ({body.current_price}) cannot exceed legal MRP ({body.mrp}).",
        )

    existing = next((s for s in state["skus"] if s["sku_id"] == body.sku_id), None)
    record = {
        "sku_id": body.sku_id.strip(),
        "name": body.name.strip(),
        "category": body.category.strip(),
        "base_unit_cost": body.unit_cost,
        "unit_cost": body.unit_cost,
        "current_price": body.current_price,
        "mrp": body.mrp,
        "base_daily_velocity": body.base_daily_velocity,
        "current_inventory": body.current_inventory,
        "storage_capacity": body.storage_capacity,
        "safety_stock": body.safety_stock,
        "shelf_life_days": body.shelf_life_days,
        "days_to_expiry": body.days_to_expiry,
        "last_verdict": "auto",
        "last_action": "Updated by owner" if existing else "Added by owner",
    }

    if existing:
        existing.update(record)
        verb = "Updated"
    else:
        state["skus"].append(record)
        verb = "Added"

    _db.save_state(scenario_id, state)
    _db.log_audit(
        tick=state["clock"]["tick"],
        category="catalog",
        sku_id=body.sku_id,
        verdict="auto",
        message=f"Owner {verb.lower()} SKU '{body.name}' (MRP: {body.mrp}, Price: {body.current_price}).",
        details=record,
    )
    return {
        "product": record,
        "state": state,
        "audit_logs": _db.list_audit_logs(),
    }


@router.post("/products/import-csv")
async def api_import_products_csv(file: UploadFile = File(...)):
    """Import products from a CSV with columns:
    sku_id,name,category,unit_cost,current_price,mrp,base_daily_velocity,current_inventory,storage_capacity,safety_stock,shelf_life_days
    """
    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV file is empty or missing headers.")

    loaded = _db.load_state()
    if loaded is None:
        state = reset_simulation(_db, "heatwave")
        scenario_id = "heatwave"
    else:
        scenario_id, state = loaded

    by_id = {s["sku_id"]: s for s in state["skus"]}
    imported = 0

    for row in reader:
        sku_id = (row.get("sku_id") or "").strip()
        if not sku_id:
            continue
        mrp_raw = (row.get("mrp") or "").strip()
        shelf_raw = (row.get("shelf_life_days") or "").strip()
        unit_cost = float(row["unit_cost"])
        current_price = float(row["current_price"])
        mrp = float(mrp_raw) if mrp_raw else None
        shelf_life = float(shelf_raw) if shelf_raw else None

        record = {
            "sku_id": sku_id,
            "name": (row.get("name") or sku_id).strip(),
            "category": (row.get("category") or "general").strip(),
            "base_unit_cost": unit_cost,
            "unit_cost": unit_cost,
            "current_price": current_price,
            "mrp": mrp,
            "base_daily_velocity": float(row.get("base_daily_velocity") or 10),
            "current_inventory": int(float(row.get("current_inventory") or 0)),
            "storage_capacity": int(float(row.get("storage_capacity") or 100)),
            "safety_stock": float(row.get("safety_stock") or 10),
            "shelf_life_days": shelf_life,
            "days_to_expiry": shelf_life,
            "last_verdict": "auto",
            "last_action": "Imported via CSV",
        }
        if sku_id in by_id:
            by_id[sku_id].update(record)
        else:
            state["skus"].append(record)
            by_id[sku_id] = record
        imported += 1

    _db.save_state(scenario_id, state)
    _db.log_audit(
        tick=state["clock"]["tick"],
        category="catalog",
        sku_id="bulk_csv",
        verdict="auto",
        message=f"Owner imported {imported} product(s) from CSV '{file.filename}'.",
        details={"filename": file.filename, "imported_count": imported},
    )
    return {
        "imported_count": imported,
        "state": state,
        "audit_logs": _db.list_audit_logs(),
    }


@router.get("/settings")
def api_get_settings():
    saved = _db.load_owner_settings()
    if saved is not None:
        return {"settings": saved}
    guardrails = load_config("guardrails.default.yaml", GuardrailConfig)
    loaded = _db.load_state()
    store_name = loaded[1]["store"]["name"] if loaded else "FreshMart Neighborhood Grocery"
    lat = loaded[1]["store"].get("latitude", 11.0168) if loaded else 11.0168
    lon = loaded[1]["store"].get("longitude", 76.9558) if loaded else 76.9558
    return {
        "settings": {
            "store_name": store_name,
            "latitude": lat,
            "longitude": lon,
            "min_margin_pct": guardrails.min_margin_pct,
            "max_auto_price_swing_pct": guardrails.max_auto_price_swing_pct,
            "max_price_increase_hard_cap_pct": guardrails.max_price_increase_hard_cap_pct,
            "clearance_min_price_pct_of_cost": guardrails.clearance_min_price_pct_of_cost,
            "auto_po_budget_cap": guardrails.auto_po_budget_cap,
        }
    }


@router.put("/settings")
def api_update_settings(body: OwnerSettingsUpdate):
    if body.max_price_increase_hard_cap_pct < body.max_auto_price_swing_pct:
        raise HTTPException(
            status_code=400,
            detail="max_price_increase_hard_cap_pct must be >= max_auto_price_swing_pct",
        )
    data = body.model_dump()
    _db.save_owner_settings(data)

    loaded = _db.load_state()
    if loaded is not None:
        scenario_id, state = loaded
        state["store"]["name"] = body.store_name
        state["store"]["latitude"] = body.latitude
        state["store"]["longitude"] = body.longitude
        _db.save_state(scenario_id, state)

    return {"settings": data}
