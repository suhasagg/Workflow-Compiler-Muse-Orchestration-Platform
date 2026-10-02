import re
from app.models import CompileRequest, WorkflowSpec, WorkflowNode, WorkflowEdge, NodeKind

class WorkflowCompiler:
    """
    Deterministic baseline compiler. Production deployments can replace the planning
    front-end with an LLM, but MUST pass the generated spec through the same validator.
    """
    def compile(self, req: CompileRequest) -> WorkflowSpec:
        goal = req.goal.strip()
        if not goal:
            raise ValueError("goal is empty")

        # Explicit tool hints are the safest natural-language compilation interface.
        # Example hints: {"tools":["github.search","jira.search"], "approval_before":"report.publish"}
        hinted = [str(x) for x in req.hints.get("tools", [])]
        if not hinted:
            # Conservative extraction: `tool:foo.bar` tokens in natural language.
            hinted = re.findall(r"\btool:([A-Za-z0-9_.-]+)", goal)

        nodes, edges = [], []
        previous = None
        for i, tool in enumerate(hinted):
            nid = f"tool_{i+1}"
            nodes.append(WorkflowNode(
                id=nid, kind=NodeKind.tool, tool=tool,
                description=f"Invoke {tool}", arguments={"$input":"$run.inputs"}
            ))
            if previous:
                edges.append(WorkflowEdge(source=previous,target=nid))
            previous = nid

        if not nodes:
            nodes.append(WorkflowNode(
                id="understand_goal", kind=NodeKind.transform,
                description="Create a structured representation of the supplied goal",
                expression="identity"
            ))
            previous = "understand_goal"

        approval_tool = req.hints.get("approval_before")
        if approval_tool:
            aid = "approval_gate"
            nodes.append(WorkflowNode(id=aid,kind=NodeKind.approval,description=f"Approve execution of {approval_tool}"))
            edges.append(WorkflowEdge(source=previous,target=aid))
            tid = "approved_tool"
            nodes.append(WorkflowNode(id=tid,kind=NodeKind.tool,tool=str(approval_tool),
                                      description=f"Invoke approved tool {approval_tool}",
                                      arguments={"$input":"$run.inputs"}))
            edges.append(WorkflowEdge(source=aid,target=tid))
        return WorkflowSpec(
            name=req.hints.get("name","compiled-workflow"),
            goal=goal,nodes=nodes,edges=edges,
            metadata={"compiler":"deterministic-v1"}
        )
