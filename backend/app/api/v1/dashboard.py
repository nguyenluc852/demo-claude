from fastapi import APIRouter, Query

from app.common.deps import AccessDep
from app.common.schemas import DataResponse
from app.core.constants import Business, QueryParam, Route, Tag
from app.schemas.dashboard import DashboardSummary, RevenueSeries
from app.services.dashboard import dashboard_service

router = APIRouter(tags=[Tag.DASHBOARD])


@router.get(Route.DASHBOARD_SUMMARY, response_model=DataResponse[DashboardSummary])
async def summary(
    access: AccessDep,
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
) -> DataResponse[DashboardSummary]:
    """Without `building_id` the counters add up accessible buildings."""
    return DataResponse(
        data=await dashboard_service.summary(allowed_building_ids=access.readable_ids(building_id))
    )


@router.get(Route.DASHBOARD_REVENUE, response_model=DataResponse[RevenueSeries])
async def revenue(
    access: AccessDep,
    months: int = Query(
        default=Business.REVENUE_MONTHS,
        ge=Business.QUARTER_MONTHS,
        le=Business.REVENUE_MONTHS,
        alias=QueryParam.MONTHS,
    ),
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
) -> DataResponse[RevenueSeries]:
    """`months` selects the window: 3 for the quarter, 12 for the rolling year."""
    return DataResponse(
        data=await dashboard_service.revenue(
            months, allowed_building_ids=access.readable_ids(building_id)
        )
    )
