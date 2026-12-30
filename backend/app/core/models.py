"""Import every module's models here so Alembic autogenerate sees them."""

from app.jobs.models import JobRun
from app.modules.alerts.models import Alert, AlertRule, AlertSettings
from app.modules.auth.models import AppUser, PasswordReset
from app.modules.captures.models import Capture
from app.modules.catalog.models import (
    CatalogProduct,
    Crop,
    CropScale,
    FarmStagePref,
    SoilTextureClass,
    StageDd,
    StageDef,
    TrainingSystem,
    Variety,
    VarietyChill,
)
from app.modules.compliance.models import ComplianceRecord, FarmFeature, WaterPermit
from app.modules.dashboards.models import DashboardChart
from app.modules.equipment.models import (
    Machine,
    MachineRate,
    MachineUpkeep,
    MachineUse,
    Maintenance,
)
from app.modules.exports.models import ExportLink
from app.modules.farms.models import Farm
from app.modules.forage.models import ForageCut
from app.modules.harvest.models import HarvestEntry, HarvestQuality
from app.modules.inputs.models import CostLine, Price, StockMove
from app.modules.labour.models import (
    Attendance,
    AttendanceDay,
    LabourLog,
    Worker,
    WorkerInvite,
    WorkerRate,
)
from app.modules.maps.models import MapPatch
from app.modules.operations.models import (
    Operation,
    OperationProduct,
    OperationSafety,
    Product,
)
from app.modules.people.models import Qualification
from app.modules.pests.models import Trap, TrapCount
from app.modules.phenology.models import BlockSeason, StageObservation, StagePrediction
from app.modules.pivots.models import Pivot, PivotLog, PivotLogProduct, PivotSpeedCalibration
from app.modules.plans.models import (
    AssetMaintenance,
    CropPlan,
    CropPlanWeek,
    IpmEntry,
    PlanChange,
    Protocol,
    ProtocolSignoff,
)
from app.modules.registry.models import Block, IrrigationLayout, Planting, RecordVersion, Valve
from app.modules.seasons.models import FarmCropSeason
from app.modules.soilwater.models import (
    IrrigationEvent,
    IrrigationSettings,
    SoilCheck,
    SoilProfile,
    WaterBalanceDaily,
)
from app.modules.station.models import (
    CapacityDecision,
    Pump,
    PumpBlock,
    PumpWindow,
    Station,
    WaterSource,
)
from app.modules.tasks.models import FarmTask
from app.modules.weather.models import (
    FarmThresholds,
    GddSetting,
    GddSettingBlock,
    HistoryDaily,
    WeatherDaily,
    WeatherHourly,
)

__all__ = [
    "PasswordReset",
    "WorkerInvite",
    "WorkerRate",
    "AssetMaintenance",
    "CropPlan",
    "CropPlanWeek",
    "IpmEntry",
    "PlanChange",
    "Protocol",
    "ProtocolSignoff",
    "Qualification",
    "Alert",
    "AlertRule",
    "AlertSettings",
    "AppUser",
    "Attendance",
    "AttendanceDay",
    "Block",
    "BlockSeason",
    "CapacityDecision",
    "ComplianceRecord",
    "FarmFeature",
    "WaterPermit",
    "Capture",
    "CostLine",
    "CatalogProduct",
    "Crop",
    "DashboardChart",
    "CropScale",
    "ExportLink",
    "Farm",
    "FarmTask",
    "FarmStagePref",
    "FarmThresholds",
    "FarmCropSeason",
    "GddSetting",
    "GddSettingBlock",
    "ForageCut",
    "HarvestEntry",
    "HarvestQuality",
    "HistoryDaily",
    "IrrigationEvent",
    "IrrigationLayout",
    "IrrigationSettings",
    "JobRun",
    "LabourLog",
    "Machine",
    "MapPatch",
    "Trap",
    "TrapCount",
    "MachineRate",
    "MachineUse",
    "Maintenance",
    "MachineUpkeep",
    "Operation",
    "Pivot",
    "PivotLog",
    "PivotLogProduct",
    "PivotSpeedCalibration",
    "OperationProduct",
    "OperationSafety",
    "Planting",
    "Price",
    "Product",
    "Pump",
    "PumpBlock",
    "PumpWindow",
    "RecordVersion",
    "SoilCheck",
    "SoilProfile",
    "SoilTextureClass",
    "StageDd",
    "StageDef",
    "Station",
    "StageObservation",
    "StagePrediction",
    "StockMove",
    "TrainingSystem",
    "Valve",
    "Variety",
    "VarietyChill",
    "WaterSource",
    "Worker",
    "WaterBalanceDaily",
    "WeatherDaily",
    "WeatherHourly",
]
