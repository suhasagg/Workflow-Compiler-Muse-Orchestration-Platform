from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from app.models import CompileRequest, RunRequest, WorkflowSpec
from app.compiler import WorkflowCompiler
from app.validator import WorkflowValidator
from app.executor import WorkflowExecutor
from app.security import principal_from_auth, require
from app.observability import COMPILES, RUNS, RUN_LATENCY
from app.approvals import ApprovalStore

app=FastAPI(title="Workflow Compiler",version="1.0.0")
compiler=WorkflowCompiler(); validator=WorkflowValidator(); executor=WorkflowExecutor(); approvals=ApprovalStore()

@app.get("/health/live")
async def live(): return {"status":"ok"}

@app.get("/health/ready")
async def ready():
    try:
        await executor.checkpoints.redis.ping()
        return {"status":"ready"}
    except Exception as e: raise HTTPException(503,str(e))

@app.post("/v1/compile",response_model=WorkflowSpec)
async def compile_workflow(req:CompileRequest,p=Depends(principal_from_auth)):
    require(p,"workflow:compile")
    try:
        wf=compiler.compile(req); validator.validate(wf); COMPILES.labels("ok").inc(); return wf
    except Exception:
        COMPILES.labels("error").inc(); raise

@app.post("/v1/validate")
async def validate_workflow(wf:WorkflowSpec,p=Depends(principal_from_auth)):
    require(p,"workflow:compile"); validator.validate(wf); return {"valid":True}

@app.post("/v1/run")
async def run_workflow(req:RunRequest,p=Depends(principal_from_auth)):
    require(p,"workflow:run")
    with RUN_LATENCY.time():
        result=await executor.run(p.tenant,req.workflow,req.inputs)
    RUNS.labels(result.status).inc()
    return result

@app.post("/v1/runs/{run_id}/approvals/{node_id}")
async def approve(run_id:str,node_id:str,p=Depends(principal_from_auth)):
    require(p,"workflow:approve")
    return await approvals.approve(p.tenant,run_id,node_id,p.subject)

@app.get("/v1/runs/{run_id}")
async def get_run(run_id:str,p=Depends(principal_from_auth)):
    state=await executor.checkpoints.load(p.tenant,run_id)
    if not state: raise HTTPException(404,"run not found")
    return state

@app.get("/metrics")
async def metrics(): return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
