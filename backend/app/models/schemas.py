"""Request/response schemas. Extend these with response models as needed."""
from pydantic import BaseModel, Field, ConfigDict

class ZoneCreate(BaseModel):
    """Validated zone registration payload."""
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    site_code: str = Field(min_length=1, max_length=40)
    min_compliance_pct: float = Field(ge=50.0, le=100.0)

# TODO: define schemas for person detections, inspection results, paginated
# history, and zone statistics. Keep API response fields consistent with README.
