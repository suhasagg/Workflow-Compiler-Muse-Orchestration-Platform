from app.compiler import WorkflowCompiler
from app.models import CompileRequest
def test_compiles_hinted_tools():
    wf=WorkflowCompiler().compile(CompileRequest(goal="prepare engineering brief",hints={"tools":["github.search","jira.search"]}))
    assert [n.tool for n in wf.nodes]==["github.search","jira.search"]
