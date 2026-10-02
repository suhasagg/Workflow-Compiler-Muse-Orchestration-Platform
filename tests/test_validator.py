import pytest
from app.models import WorkflowSpec, WorkflowNode, WorkflowEdge, NodeKind
from app.validator import WorkflowValidator, WorkflowValidationError

def test_valid_dag():
    wf=WorkflowSpec(name="x",goal="x",nodes=[
        WorkflowNode(id="a",kind=NodeKind.transform,expression="identity"),
        WorkflowNode(id="b",kind=NodeKind.join)
    ],edges=[WorkflowEdge(source="a",target="b")])
    assert WorkflowValidator().validate(wf)==[]

def test_cycle_rejected():
    wf=WorkflowSpec(name="x",goal="x",nodes=[
        WorkflowNode(id="a",kind=NodeKind.join),WorkflowNode(id="b",kind=NodeKind.join)
    ],edges=[WorkflowEdge(source="a",target="b"),WorkflowEdge(source="b",target="a")])
    with pytest.raises(WorkflowValidationError): WorkflowValidator().validate(wf)
