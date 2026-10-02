import asyncio, uuid
from collections import defaultdict
from app.models import WorkflowSpec, NodeKind, NodeResult, RunResult
from app.validator import WorkflowValidator
from app.expressions import SafeExpressions
from app.gateway import ConnectorGatewayClient
from app.checkpoint import CheckpointStore
from app.config import settings

class WorkflowExecutor:
    def __init__(self):
        self.validator=WorkflowValidator()
        self.gateway=ConnectorGatewayClient()
        self.checkpoints=CheckpointStore()
        self.semaphore=asyncio.Semaphore(settings.max_parallel_nodes)

    async def run(self, tenant: str, wf: WorkflowSpec, inputs: dict, run_id: str | None=None):
        self.validator.validate(wf)
        run_id = run_id or str(uuid.uuid4())
        nodes={n.id:n for n in wf.nodes}
        incoming=defaultdict(list); outgoing=defaultdict(list)
        for e in wf.edges:
            incoming[e.target].append(e); outgoing[e.source].append(e)

        results: dict[str,NodeResult]={}
        pending=set(nodes)
        while pending:
            ready=[]
            for nid in list(pending):
                deps=incoming[nid]
                if all(e.source in results for e in deps):
                    if self._edge_allows(deps,results):
                        ready.append(nid)
                    else:
                        results[nid]=NodeResult(node_id=nid,status="skipped")
                        pending.remove(nid)
            if not ready and pending:
                # Waiting approvals are resumable; otherwise graph is stuck.
                if any(r.status=="waiting_approval" for r in results.values()):
                    await self._save(tenant,run_id,wf,inputs,results)
                    return RunResult(run_id=run_id,status="waiting_approval",node_results=results)
                raise RuntimeError(f"workflow cannot make progress: {sorted(pending)}")
            batch=await asyncio.gather(*(self._execute_node(run_id,nodes[nid],inputs,results) for nid in ready))
            for r in batch:
                results[r.node_id]=r; pending.remove(r.node_id)
            await self._save(tenant,run_id,wf,inputs,results)
            if any(r.status=="waiting_approval" for r in batch):
                return RunResult(run_id=run_id,status="waiting_approval",node_results=results)

        status="failed" if any(r.status=="failed" for r in results.values()) else "succeeded"
        return RunResult(run_id=run_id,status=status,node_results=results)

    def _edge_allows(self, deps, results):
        for e in deps:
            r=results[e.source]
            if e.when=="always": continue
            if e.when=="success" and r.status!="succeeded": return False
            if e.when=="failure" and r.status!="failed": return False
            if e.when=="true" and not bool(r.output): return False
            if e.when=="false" and bool(r.output): return False
        return True

    def _upstream_value(self,node,inputs,results):
        return {"inputs":inputs,"results":{k:v.model_dump() for k,v in results.items()}}

    async def _execute_node(self, run_id, node, inputs, results):
        async with self.semaphore:
            if node.kind==NodeKind.approval:
                return NodeResult(node_id=node.id,status="waiting_approval",output={"approval_required":True})
            value=self._upstream_value(node,inputs,results)
            if node.kind==NodeKind.transform:
                return NodeResult(node_id=node.id,status="succeeded",output=SafeExpressions.transform(node.expression,value),attempts=1)
            if node.kind==NodeKind.condition:
                return NodeResult(node_id=node.id,status="succeeded",output=SafeExpressions.condition(node.expression,value),attempts=1)
            if node.kind==NodeKind.join:
                return NodeResult(node_id=node.id,status="succeeded",output=value,attempts=1)
            if node.kind==NodeKind.tool:
                last=None
                for attempt in range(1,node.retry.max_attempts+1):
                    try:
                        args = inputs if node.arguments.get("$input")=="$run.inputs" else node.arguments
                        timeout=node.timeout_seconds or settings.node_timeout_seconds
                        output=await asyncio.wait_for(
                            self.gateway.invoke(node.tool,args,f"{run_id}:{node.id}"), timeout=timeout
                        )
                        return NodeResult(node_id=node.id,status="succeeded",output=output,attempts=attempt)
                    except Exception as e:
                        last=e
                        if attempt<node.retry.max_attempts:
                            await asyncio.sleep(node.retry.backoff_seconds*(2**(attempt-1)))
                return NodeResult(node_id=node.id,status="failed",error=str(last)[:4000],attempts=node.retry.max_attempts)
            return NodeResult(node_id=node.id,status="failed",error="unsupported node kind")

    async def _save(self,tenant,run_id,wf,inputs,results):
        await self.checkpoints.save(tenant,run_id,{
            "workflow":wf.model_dump(),"inputs":inputs,
            "results":{k:v.model_dump() for k,v in results.items()}
        })
