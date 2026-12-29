"""Create one successful trace and one intentionally failed graph trace (mock input)."""
from dotenv import load_dotenv
load_dotenv()
from langsmith import traceable
from langchain_core.tracers.langchain import wait_for_all_tracers
from agent import build_graph
from demo import seed,BASE
import os

@traceable(name='repair-confirmation-demo')
def invoke(payload):
    return build_graph().invoke(payload)

if __name__=='__main__':
    if os.getenv('LANGSMITH_TRACING','').lower()!='true' or not os.getenv('LANGSMITH_API_KEY'):
        raise SystemExit('Configure LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env first.')
    good={'visit':seed()[0],'key':'1','reply':BASE+'10:00','schedule':seed(),'use_llm':False}
    print('Successful trace result:',invoke(good)['action'])
    try:
        bad=dict(good); del bad['visit']  # Simulate malformed booking payload, not a real customer failure.
        invoke(bad)
    except KeyError as exc:
        print('Intentionally failed trace:',type(exc).__name__,str(exc))
    else:
        raise AssertionError('Missing visit unexpectedly succeeded')
    finally:
        wait_for_all_tracers()
    print('Open your LangSmith project and share the two actual trace URLs.')
