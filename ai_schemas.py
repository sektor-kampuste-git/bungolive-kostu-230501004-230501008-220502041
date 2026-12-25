"""Typed boundary for provider output and source-grounded recommendations."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, create_model, model_validator

from amenities import FEATURES

ISO_DATE = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]


class SearchFields(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    guests: int | None = Field(default=None, ge=1, le=30)
    check_in: ISO_DATE | None = None
    check_out: ISO_DATE | None = None
    budget: int | None = Field(default=None, ge=1, le=10_000_000)
    budget_type: Literal["nightly", "total"] | None = None
    unsupported_requirement: str | None = Field(default=None, max_length=120)


SearchOutput = create_model(
    "SearchOutput",
    __base__=SearchFields,
    **{key: (StrictBool | None, None) for key in FEATURES},
)


class SourceChunk(BaseModel):
    model_config = ConfigDict(strict=True)

    ilan_id: int = Field(gt=0)
    parca_no: int = Field(gt=0)
    alan: Literal["description", "pets_allowed", "amenities"]
    metin: str = Field(min_length=1)
    kaynak: str
    guncelleme_tarihi: ISO_DATE


class GroundedRecommendation(BaseModel):
    model_config = ConfigDict(strict=True)

    ilan_id: int = Field(gt=0)
    rag_score: float = Field(ge=0, le=1)
    rag_sources: list[SourceChunk] = Field(min_length=1)
    rag_explanation: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_sources(self) -> "GroundedRecommendation":
        if any(
            source.ilan_id != self.ilan_id or source.metin not in self.rag_explanation
            for source in self.rag_sources
        ):
            raise ValueError("Önerinin açıklaması ve kaynağı aynı ilanla eşleşmeli.")
        return self
