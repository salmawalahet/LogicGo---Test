"""
HelmetGuard Zone Management API.
"""

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError


router = APIRouter(
    prefix="/zones",
    tags=["Zones"]
)


# ---------------- REQUEST SCHEMA ----------------

class ZoneCreate(BaseModel):
    """Input schema for creating a monitoring zone."""

    name: str = Field(min_length=1, max_length=100)
    site_code: str = Field(min_length=1, max_length=50)
    min_compliance_pct: float = Field(ge=50, le=100)


# ---------------- CREATE ZONE ----------------

@router.post("/", status_code=201)
def create_zone(data: ZoneCreate, request: Request):
    """
    Create a new monitoring zone.

    Site codes must be unique.
    """

    db = request.app.state.db

    zone = {
        "name": data.name.strip(),
        "site_code": data.site_code.strip().upper(),
        "min_compliance_pct": data.min_compliance_pct,
        "created_at": datetime.now(timezone.utc)
    }

    if not zone["name"] or not zone["site_code"]:
        raise HTTPException(
            status_code=422,
            detail="Zone name and site code cannot be blank."
        )

    try:
        result = db["zones"].insert_one(zone)

    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="A zone with this site_code already exists."
        )

    zone["zone_id"] = str(result.inserted_id)
    zone.pop("_id", None)

    return {
        "success": True,
        "message": "Zone created successfully.",
        "zone": zone
    }


# ---------------- LIST ZONES ----------------

@router.get("/")
def get_zones(request: Request):
    """
    Retrieve all zones with their inspection counts.
    """

    db = request.app.state.db

    zones = []

    for zone in db["zones"].find().sort("created_at", -1):
        zone_id = str(zone["_id"])

        inspection_count = db["inspections"].count_documents({
            "zone_id": zone_id
        })

        zones.append({
            "zone_id": zone_id,
            "name": zone["name"],
            "site_code": zone["site_code"],
            "min_compliance_pct": zone["min_compliance_pct"],
            "created_at": zone.get("created_at"),
            "inspection_count": inspection_count
        })

    return {
        "success": True,
        "total": len(zones),
        "zones": zones
    }


# ---------------- DELETE ZONE ----------------

@router.delete("/{zone_id}")
def delete_zone(zone_id: str, request: Request):
    """
    Delete a zone and all its associated inspections.
    """

    db = request.app.state.db

    if not ObjectId.is_valid(zone_id):
        raise HTTPException(
            status_code=404,
            detail="Zone not found."
        )

    result = db["zones"].delete_one({
        "_id": ObjectId(zone_id)
    })

    if result.deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Zone not found."
        )

    deleted_inspections = db["inspections"].delete_many({
        "zone_id": zone_id
    }).deleted_count

    return {
        "success": True,
        "message": "Zone and associated inspections deleted successfully.",
        "deleted_zone_id": zone_id,
        "deleted_inspections": deleted_inspections
    }
