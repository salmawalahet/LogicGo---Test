"""
HelmetGuard Inspection API.

Handles image validation, person detection, PPE classification,
inspection persistence, paginated history and annotated images.
"""

from datetime import datetime, timezone
from io import BytesIO
import math

import cv2
import numpy as np

from bson import ObjectId
from fastapi import (
    APIRouter,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile
)
from fastapi.responses import StreamingResponse


router = APIRouter(tags=["inspections"])

MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png"
}

ALLOWED_SIGNATURES = (
    b"\xff\xd8\xff",
    b"\x89PNG\r\n\x1a\n"
)

VALID_STATUSES = {
    "SAFE",
    "WARNING",
    "VIOLATION"
}


def serialize_inspection(document):
    """Convert an inspection MongoDB document into JSON-safe data."""

    return {
        "inspection_id": str(document["_id"]),
        "zone_id": document["zone_id"],
        "created_at": document["created_at"].isoformat(),
        "total_people": document["total_people"],
        "compliant_count": document["compliant_count"],
        "no_helmet_count": document["no_helmet_count"],
        "uncertain_count": document["uncertain_count"],
        "compliance_pct": document["compliance_pct"],
        "status": document["status"],
        "detections": document["detections"]
    }


@router.post("/zones/{zone_id}/inspect", status_code=201)
async def inspect_zone(
    zone_id: str,
    request: Request,
    file: UploadFile = File(...),
    conf_threshold: float = Query(
        0.25,
        ge=0.2,
        le=0.9
    )
):
    """
    Inspect a zone using person detection and PPE classification.

    Accepts JPEG/PNG images up to 5 MB.
    Saves detection results and the annotated image in MongoDB.
    """

    db = request.app.state.db
    detector = request.app.state.detector

    # 1. Validate zone ID.
    if not ObjectId.is_valid(zone_id):
        raise HTTPException(
            status_code=404,
            detail="Zone not found."
        )

    zone = db["zones"].find_one({
        "_id": ObjectId(zone_id)
    })

    if not zone:
        raise HTTPException(
            status_code=404,
            detail="Zone not found."
        )

    # 2. Validate file content type.
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only JPEG and PNG images are allowed."
        )

    # Read at most 5 MB + 1 byte to enforce the limit.
    image_bytes = await file.read(MAX_IMAGE_SIZE + 1)

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded image is empty."
        )

    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=400,
            detail="Image size must not exceed 5 MB."
        )

    # 3. Verify actual image signature.
    if not any(
        image_bytes.startswith(signature)
        for signature in ALLOWED_SIGNATURES
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid image file. Upload a valid JPEG or PNG."
        )

    # 4. Decode image.
    image_array = np.frombuffer(
        image_bytes,
        dtype=np.uint8
    )

    image = cv2.imdecode(
        image_array,
        cv2.IMREAD_COLOR
    )

    if image is None or image.size == 0:
        raise HTTPException(
            status_code=400,
            detail="Unable to decode uploaded image."
        )

    # 5. Run person detection.
    try:
        people = detector.detect_people(
            image,
            conf_threshold=conf_threshold
        )
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Person detection failed: {str(error)}"
        )

    annotated = image.copy()
    detections = []

    compliant_count = 0
    no_helmet_count = 0
    uncertain_count = 0

    # 6. Run full-image + context-fallback helmet prediction once for all people.
    helmet_error = None
    try:
        per_person_predictions = detector.predict_helmets_for_people(
            image,
            people,
            conf_threshold=0.20
        )
    except Exception as error:
        per_person_predictions = {}
        helmet_error = str(error)

    # 7. Classify each detected person.
    for person in people:

        head_crop = person["head_crop"]

        if helmet_error is not None:
            predictions = []
            classification = {
                "status": "UNCERTAIN",
                "reason": f"Classification unavailable: {helmet_error}",
                "confidence": 0.0
            }
        else:
            try:
                predictions = per_person_predictions.get(
                    person["person_id"],
                    []
                )

                classification = detector.classify_helmet(
                    head_crop,
                    predictions
                )

            except Exception as error:
                predictions = []
                classification = {
                    "status": "UNCERTAIN",
                    "reason": f"Classification unavailable: {str(error)}",
                    "confidence": 0.0
                }

        person_status = classification["status"]

        if person_status == "COMPLIANT":
            compliant_count += 1
            color = (0, 180, 0)

        elif person_status == "NO_HELMET":
            no_helmet_count += 1
            color = (0, 0, 255)

        else:
            uncertain_count += 1
            color = (0, 165, 255)

        # Extract HSV and edge features.
        try:
            features = detector.extract_head_features(head_crop)
        except Exception:
            features = {}

        x1, y1, x2, y2 = person["bbox"]

        # Draw bounding box and classification label.
        cv2.rectangle(
            annotated,
            (x1, y1),
            (x2, y2),
            color,
            2
        )

        label = f"Person {person['person_id']}: {person_status}"

        cv2.putText(
            annotated,
            label,
            (x1, max(20, y1 - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2
        )

        detections.append({
            "person_id": person["person_id"],
            "bbox": person["bbox"],
            "person_confidence": round(
                person["confidence"], 4
            ),
            "helmet_status": person_status,
            "helmet_confidence": classification["confidence"],
            "reason": classification["reason"],
            "head_crop_width": person["head_width"],
            "head_crop_height": person["head_height"],
            "features": features,
            "helmet_predictions": predictions
        })

    # 7. Calculate confirmed compliance percentage.
    total_people = len(people)

    if total_people > 0:
        compliance_pct = round(
            (compliant_count / total_people) * 100,
            2
        )
    else:
        compliance_pct = 0.0

    # Uncertain detections are not counted as compliant.
    minimum_compliance = zone["min_compliance_pct"]

    if total_people > 0 and compliance_pct == 100:
        inspection_status = "SAFE"

    elif compliance_pct >= minimum_compliance:
        inspection_status = "WARNING"

    else:
        inspection_status = "VIOLATION"

    # 8. Encode annotated image as JPEG.
    success, encoded_image = cv2.imencode(
        ".jpg",
        annotated
    )

    if not success:
        raise HTTPException(
            status_code=500,
            detail="Unable to generate annotated image."
        )

    annotated_bytes = encoded_image.tobytes()

    # 9. Save inspection in MongoDB.
    created_at = datetime.now(timezone.utc)

    inspection = {
        "zone_id": zone_id,
        "created_at": created_at,
        "total_people": total_people,
        "compliant_count": compliant_count,
        "no_helmet_count": no_helmet_count,
        "uncertain_count": uncertain_count,
        "compliance_pct": compliance_pct,
        "status": inspection_status,
        "conf_threshold": conf_threshold,
        "detections": detections,
        "annotated_image": annotated_bytes,
        "original_image": image_bytes
    }

    result = db["inspections"].insert_one(inspection)

    inspection["_id"] = result.inserted_id

    return {
        "success": True,
        "message": "Inspection completed successfully.",
        "inspection": serialize_inspection(inspection)
    }


@router.get("/zones/{zone_id}/inspections")
async def inspection_history(
    zone_id: str,
    request: Request,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100)
):
    """Return paginated inspection history with optional status filter."""

    db = request.app.state.db

    if not ObjectId.is_valid(zone_id):
        raise HTTPException(
            status_code=404,
            detail="Zone not found."
        )

    zone = db["zones"].find_one({
        "_id": ObjectId(zone_id)
    })

    if not zone:
        raise HTTPException(
            status_code=404,
            detail="Zone not found."
        )

    if status is not None:
        status = status.upper()

        if status not in VALID_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Status must be SAFE, WARNING or VIOLATION."
            )

    query = {
        "zone_id": zone_id
    }

    if status:
        query["status"] = status

    total = db["inspections"].count_documents(query)

    skip = (page - 1) * page_size

    cursor = (
        db["inspections"]
        .find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
    )

    records = [
        serialize_inspection(document)
        for document in cursor
    ]

    return {
        "success": True,
        "zone_id": zone_id,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
        "inspections": records
    }


@router.get("/inspections/{inspection_id}/annotated")
async def annotated_image(
    inspection_id: str,
    request: Request
):
    """Retrieve the annotated JPEG image for an inspection."""

    db = request.app.state.db

    if not ObjectId.is_valid(inspection_id):
        raise HTTPException(
            status_code=404,
            detail="Inspection not found."
        )

    inspection = db["inspections"].find_one(
        {"_id": ObjectId(inspection_id)},
        {"annotated_image": 1}
    )

    if not inspection:
        raise HTTPException(
            status_code=404,
            detail="Inspection not found."
        )

    image_bytes = inspection.get("annotated_image")

    if not image_bytes:
        raise HTTPException(
            status_code=404,
            detail="Annotated image not found."
        )

    return StreamingResponse(
        BytesIO(bytes(image_bytes)),
        media_type="image/jpeg",
        headers={
            "Content-Disposition": "inline; filename=annotated.jpg"
        }
    )


@router.get("/stats")
async def inspection_stats(
    request: Request,
    zone_id: str | None = None
):
    """
    Return inspection statistics using MongoDB aggregation.

    Supports global statistics or statistics for a specific zone.
    """

    db = request.app.state.db

    match_filter = {}

    if zone_id:
        if not ObjectId.is_valid(zone_id):
            raise HTTPException(
                status_code=404,
                detail="Zone not found."
            )

        zone = db["zones"].find_one({
            "_id": ObjectId(zone_id)
        })

        if not zone:
            raise HTTPException(
                status_code=404,
                detail="Zone not found."
            )

        match_filter["zone_id"] = zone_id

    pipeline = [
        {
            "$match": match_filter
        },
        {
            "$group": {
                "_id": None,

                "total_inspections": {
                    "$sum": 1
                },

                "average_compliance_pct": {
                    "$avg": "$compliance_pct"
                },

                "total_violations": {
                    "$sum": {
                        "$cond": [
                            {"$eq": ["$status", "VIOLATION"]},
                            1,
                            0
                        ]
                    }
                },

                "peak_headcount": {
                    "$max": "$total_people"
                }
            }
        }
    ]

    results = list(
        db["inspections"].aggregate(pipeline)
    )

    if results:
        stats = results[0]
    else:
        stats = {
            "total_inspections": 0,
            "average_compliance_pct": 0,
            "total_violations": 0,
            "peak_headcount": 0
        }

    return {
        "success": True,
        "zone_id": zone_id,
        "total_inspections": stats["total_inspections"],
        "average_compliance_pct": round(
            stats["average_compliance_pct"] or 0,
            2
        ),
        "total_violations": stats["total_violations"],
        "peak_headcount": stats["peak_headcount"] or 0
    }
