"""Curated sample PR catalog endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.samples import SampleListResponse, SampleSummary
from app.services.sample_loader import list_samples, load_sample

router = APIRouter(prefix="/api", tags=["samples"])


@router.get("/samples", response_model=SampleListResponse)
async def get_samples() -> SampleListResponse:
    """List pre-loaded sample PRs available for instant review demos."""
    return SampleListResponse(samples=list_samples())


@router.get("/samples/{sample_id}", response_model=SampleSummary)
async def get_sample_summary(sample_id: str) -> SampleSummary:
    """Fetch public summary metadata for a single curated sample PR."""
    return load_sample(sample_id).summary
