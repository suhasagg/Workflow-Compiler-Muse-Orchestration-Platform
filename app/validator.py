from collections import defaultdict, deque
from app.models import WorkflowSpec, NodeKind

class WorkflowValidationError(ValueError): pass

class WorkflowValidator:
    def validate(self, wf: WorkflowSpec) -> list[str]:
        errors = []
        nodes = {n.id:n for n in wf.nodes}
        if not nodes: errors.append("workflow must contain at least one node")
        for e in wf.edges:
            if e.source not in nodes: errors.append(f"unknown edge source {e.source}")
            if e.target not in nodes: errors.append(f"unknown edge target {e.target}")
            if e.source == e.target: errors.append(f"self cycle at {e.source}")
        for n in wf.nodes:
            if n.kind == NodeKind.tool and not n.tool:
                errors.append(f"tool node {n.id} missing tool")
            if n.kind == NodeKind.condition and not n.expression:
                errors.append(f"condition node {n.id} missing expression")
        if not errors and self._has_cycle(wf):
            errors.append("workflow graph must be acyclic")
        if errors: raise WorkflowValidationError("; ".join(errors))
        return []

    def _has_cycle(self, wf):
        indeg = {n.id:0 for n in wf.nodes}
        adj = defaultdict(list)
        for e in wf.edges:
            adj[e.source].append(e.target); indeg[e.target]+=1
        q = deque([k for k,v in indeg.items() if v==0]); seen=0
        while q:
            u=q.popleft(); seen+=1
            for v in adj[u]:
                indeg[v]-=1
                if indeg[v]==0:q.append(v)
        return seen != len(indeg)
