"""Equipment and sensor channel schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class SensorDefinitionBase(BaseModel):
    channel_name: str = Field(..., min_length=1, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=100)
    unit: str = Field(..., min_length=1, max_length=32)
    min_expected: float
    max_expected: float
    warning_threshold: Optional[float] = None
    critical_threshold: Optional[float] = None
    sampling_frequency_hz: float = Field(default=1.0, gt=0)
    resolution: float = Field(default=0.01, gt=0)
    max_rate_of_change: float = Field(default=25.0, gt=0)
    is_critical: bool = True
    is_active: bool = True


class SensorDefinitionCreate(SensorDefinitionBase):
    equipment_id: Optional[int] = None


class SensorDefinitionUpdate(BaseModel):
    display_name: Optional[str] = None
    unit: Optional[str] = None
    min_expected: Optional[float] = None
    max_expected: Optional[float] = None
    warning_threshold: Optional[float] = None
    critical_threshold: Optional[float] = None
    sampling_frequency_hz: Optional[float] = Field(default=None, gt=0)
    resolution: Optional[float] = Field(default=None, gt=0)
    max_rate_of_change: Optional[float] = Field(default=None, gt=0)
    is_critical: Optional[bool] = None
    is_active: Optional[bool] = None


class SensorDefinitionRead(ORMModel, SensorDefinitionBase):
    id: int
    equipment_id: int
    created_at: datetime


class EquipmentCreate(BaseModel):
    equipment_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    equipment_type: str = Field(..., min_length=2, max_length=100)
    location: str = Field(default="Lab Bench A", max_length=160)
    description: Optional[str] = None
    operating_status: str = Field(default="RUNNING")
    sampling_frequency_hz: float = Field(default=1.0, gt=0)
    data_source_mode: str = Field(default="DEMO")
    sensors: list[SensorDefinitionBase] = Field(default_factory=list)


class EquipmentUpdate(BaseModel):
    name: Optional[str] = None
    equipment_type: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    operating_status: Optional[str] = None
    health_status: Optional[str] = None
    trust_status: Optional[str] = None
    sampling_frequency_hz: Optional[float] = Field(default=None, gt=0)
    data_source_mode: Optional[str] = None


class EquipmentRead(ORMModel):
    id: int
    equipment_code: str
    name: str
    equipment_type: str
    location: str
    description: Optional[str]
    operating_status: str
    health_status: str
    trust_status: str
    sampling_frequency_hz: float
    data_source_mode: str
    last_updated_at: Optional[datetime]
    created_at: datetime
    sensors: list[SensorDefinitionRead] = []
