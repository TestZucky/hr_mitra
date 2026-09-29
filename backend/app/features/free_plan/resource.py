"""The free plan's HTTP contract: each limit, used and allowed."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.features.free_plan.service import Allowance, FreePlan


class AllowanceResponse(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    used: int
    allowance: int

    @classmethod
    def of(cls, allowance: Allowance) -> "AllowanceResponse":
        return cls(used=allowance.used, allowance=allowance.allowance)


class FreePlanResponse(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    cvs: AllowanceResponse
    jobs: AllowanceResponse
    ai_phone_screens: AllowanceResponse

    @classmethod
    def of(cls, plan: FreePlan) -> "FreePlanResponse":
        return cls(
            cvs=AllowanceResponse.of(plan.cvs),
            jobs=AllowanceResponse.of(plan.jobs),
            ai_phone_screens=AllowanceResponse.of(plan.ai_phone_screens),
        )
