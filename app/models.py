from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator

class NodeKind(str, Enum):
    tool = "tool"
    transform = "transform"
    condition = "condition"
    approval = "approval"
    join = "join"

class RetryPolicy(BaseModel):
    max_attempts: int = Field(default=2, ge=1, le=10)
    backoff_seconds: float = Field(default=0.25, ge=0, le=60)

class WorkflowNode(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,128}$")
    kind: NodeKind
    description: str = ""
    tool: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    expression: str | None = None
    retry: RetryPolicy = Field(default_factory=RetryPolicy)
    timeout_seconds: float | None = Field(default=None, gt=0, le=3600)

class WorkflowEdge(BaseModel):
    source: str
    target: str
    when: Literal["always","true","false","success","failure"] = "success"

class WorkflowSpec(BaseModel):
    name: str
    goal: str
    version: int = 1
    nodes: list[WorkflowNode]
    edges: list[WorkflowEdge]
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def unique_nodes(self):
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate node id")
        return self

class CompileRequest(BaseModel):
    goal: str
    hints: dict[str, Any] = Field(default_factory=dict)

class RunRequest(BaseModel):
    workflow: WorkflowSpec
    inputs: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None

class NodeResult(BaseModel):
    node_id: str
    status: Literal["succeeded","failed","waiting_approval","skipped"]
    output: Any = None
    error: str | None = None
    attempts: int = 0

class RunResult(BaseModel):
    run_id: str
    status: Literal["succeeded","failed","waiting_approval"]
    node_results: dict[str, NodeResult]
