"""THUDM/AgentBench src/typings/output.py @ d1e4a10. Apache-2.0.

Adapt TaskOutput and AgentOutput for local JSON traces and Pydantic 2.
See frontend-3d/public/credits/harbor/ for source IDs and license.
"""
from pydantic import BaseModel, ConfigDict, JsonValue, model_validator

from .agentbench_status import AgentOutputStatus, SampleStatus


class TaskOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: str | int | None = None
    status: SampleStatus = SampleStatus.RUNNING
    result: JsonValue = None
    history: list[dict[str, str]] | None = None


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: AgentOutputStatus = AgentOutputStatus.NORMAL
    content: str | None = None

    @model_validator(mode="after")
    def post_validate(self):
        if self.status is AgentOutputStatus.NORMAL and self.content is None:
            raise ValueError("If status is NORMAL, content should not be None")
        return self
