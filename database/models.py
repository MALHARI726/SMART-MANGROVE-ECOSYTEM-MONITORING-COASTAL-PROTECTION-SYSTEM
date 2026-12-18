from dataclasses import dataclass
from typing import Optional


@dataclass
class DatasetMetadata:
    dataset_name: str
    provider: str
    source_url: str
    status: str
    acquisition_date: Optional[str] = None
    spatial_resolution: Optional[str] = None
    processing_date: Optional[str] = None
    quality_notes: Optional[str] = None


@dataclass
class SatelliteObservation:
    observation_date: str
    product_id: str
    cloud_percentage: float
    image_path: str
    processing_status: str
    observation_year: Optional[int] = None
    visual_path: Optional[str] = None


@dataclass
class ChangeDetectionRecord:
    earlier_observation: int
    later_observation: int
    loss_area: float
    gain_area: float
    stable_area: float
    percentage_change: float
    output_path: str
    created_at: str
    before_image_path: Optional[str] = None
    after_image_path: Optional[str] = None
