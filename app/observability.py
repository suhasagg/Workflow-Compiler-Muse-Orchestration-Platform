from prometheus_client import Counter, Histogram
COMPILES=Counter("workflow_compiles_total","Workflow compilation requests",["status"])
RUNS=Counter("workflow_runs_total","Workflow runs",["status"])
RUN_LATENCY=Histogram("workflow_run_seconds","Workflow execution latency")
