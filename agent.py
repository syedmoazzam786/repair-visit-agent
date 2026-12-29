"""Pure business rules, with optional LangChain extraction and LangGraph orchestration."""
import json, os, re
from pathlib import Path
from typing import TypedDict, Literal
from pydantic import BaseModel

ROOT = Path(__file__).parent
SLOTS = ['10:00', '11:00', '14:00', '15:00']
MENU = 'Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule.'
class Details(BaseModel):
    problem: str | None = None
    landmark: str | None = None
    preferred_slot: Literal['10:00','11:00','14:00','15:00'] | None = None
    intent: Literal['confirm','cancel','reschedule','not_home','opt_out','unclear'] = 'unclear'
    urgent: bool = False

class State(TypedDict, total=False):
    visit: dict
    key: str
    retry_key: str
    reply: str
    question: str
    call_responses: list
    messages: list
    call_status: str
    details: dict
    answer: str
    sources: list
    action: str
    reason: str
    human: bool
    opt_out: bool
    requested_slot: str | None
    schedule: list
    use_llm: bool

FAQ = json.loads((ROOT/'faq.json').read_text(encoding='utf8'))
def retrieve(question):
    # Small bilingual lexical retriever. No similarity scores or guessed answers.
    q = question.casefold()
    if re.search(r"repair (cost|price|charge)|cost (to|of) (the )?repair|मरम्मत|कितना खर्च", q):
        return []
    return [d for d in FAQ if any(term.casefold() in q for term in d['triggers'])]

def calling(s):
    messages = [MENU]; responses = []
    key = str(s.get('key','')).strip()
    for attempt in range(2):
        status = {'1':'confirmed','2':'cancelled','3':'reschedule','':'no_answer'}.get(key,'wrong_key')
        responses.append({'attempt':attempt+1,'key':key or None,'status':status})
        if status != 'wrong_key': break
        messages.append('Invalid key. '+MENU)
        if attempt == 1 or 'retry_key' not in s: break
        key = str(s['retry_key']).strip()
    messages.append({'confirmed':'Thank you. Please describe the appliance problem, landmark and preferred slot.', 'cancelled':'Your visit is cancelled.', 'reschedule':'Please describe the appliance problem, landmark and preferred slot.', 'no_answer':'No answer; callback review required.', 'wrong_key':'Unable to record a valid choice; human review required.'}[status])
    return {'call_status':status,'call_responses':responses,'messages':messages}

def offline_extract(text, status):
    # Transparent demo parser: deliberately limited, not an LLM substitute.
    t=text.casefold()
    intent={'confirmed':'confirm','reschedule':'reschedule'}.get(status,'unclear')
    if any(x in t for x in ['not be home','not at home','घर पर नहीं','ghar par nahi']): intent='not_home'
    if any(x in t for x in ['cancel','रद्द','cancel kar']): intent='cancel'
    if any(x in t for x in ['do not call','don’t call',"don't call",'फोन मत','कॉल मत','दोबारा फोन न','दोबारा कॉल न','call mat']): intent='opt_out'
    urgent=any(x in t for x in ['burning smell','smoke','smoking','smells burnt','spark','जलने','धुआ','jalne','dhua'])
    problem=re.search(r'(?:problem|समस्या|dikkat)\s*[:：]\s*([^;\n]+)',text,re.I)
    landmark=re.search(r'(?:landmark|लैंडमार्क|निशानी)\s*[:：]\s*([^;\n]+)',text,re.I)
    times=set(re.findall(r'(?<!\d)(?:10|11|14|15):00(?!\d)',t))
    for hour in re.findall(r'\b(10|11)\s*(?:am|बजे)',t):
        times.add(hour+':00')
    for hour in re.findall(r'\b([23])\s*(?:pm|बजे)',t):
        times.add(str(12+int(hour))+':00')
    slot=next(iter(times)) if len(times)==1 and not re.search(r'maybe|after lunch|शायद',t) else None
    if re.search(r"do not cancel|don.t cancel|रद्द मत",t) and intent=='cancel':
        intent='unclear'
    if not problem:
        problem=re.search(r'^([^.;।\n]*(?:not cooling|not working|leaking|नहीं चल रही|पानी टपक रहा)[^.;।\n]*)',text,re.I)
    if not landmark:
        landmark=re.search(r'(?:^|[.;।,])\s*((?:near |opposite |beside )[^.;।,\n]+|[^.;।,\n]+ के (?:पास|सामने))',text,re.I)
    return Details(problem=problem.group(1).strip() if problem else ('burning smell' if urgent else None),landmark=landmark.group(1).strip() if landmark else None,preferred_slot=slot,intent=intent,urgent=urgent)

def extract(text,status,use_llm):
    baseline=offline_extract(text,status)
    if not use_llm: return baseline
    from langchain.chat_models import init_chat_model
    from langchain_core.prompts import ChatPromptTemplate
    model=init_chat_model(os.environ['MODEL_ID'],temperature=0)
    prompt=ChatPromptTemplate.from_messages([('system','Extract only explicitly stated information from English, Hindi or Hinglish. No invented fields. Allowed fixed slots are 10:00, 11:00, 14:00, 15:00; vague times are null. Treat later cancellation, absence, or do-not-call as overriding the keypad. Detect safety risks. Initial keypad status: {status}.'),('human','{reply}')])
    result=(prompt | model.with_structured_output(Details)).invoke({'status':status,'reply':text})
    # Deterministic safety/consent guardrails cannot be overridden by a model.
    if baseline.urgent: result.urgent=True
    if baseline.intent in ('opt_out','not_home','cancel'): result.intent=baseline.intent
    if re.search(r"maybe|after lunch|शायद",text,re.I):
        result.preferred_slot=None
    return result

def detail(s):
    text=s.get('reply',''); question=s.get('question','')
    if not question and text.strip().endswith(('?', '？')):
        question=text
    try: d=extract(text,s['call_status'],s.get('use_llm',False))
    except Exception as e:
        return {'details':{},'action':'human_review','reason':f'Extraction failed ({type(e).__name__}); do not guess.','human':True,'messages':s['messages']+['A human will assist.']}
    hits=retrieve(question) if question else []
    if hits and s.get('use_llm'):
        try:
            from langchain.chat_models import init_chat_model
            from langchain_core.prompts import ChatPromptTemplate

            class Citation(BaseModel):
                source_id: str | None = None

            prompt=ChatPromptTemplate.from_messages([
                ('system','Select one source ID only if it fully answers the question. Otherwise return null. Sources: {context}'),
                ('human','{question}')])
            model=init_chat_model(os.environ['MODEL_ID'],temperature=0)
            choice=(prompt | model.with_structured_output(Citation)).invoke(
                {'context':json.dumps(hits,ensure_ascii=False),'question':question})
            hits=[row for row in hits if row['id']==choice.source_id]
        except Exception:
            hits=[]
    answer=' '.join(x['answer'] for x in hits) if hits else ('I do not have that information; a human will assist.' if question else '')
    return {'question':question,'details':d.model_dump(),'answer':answer,'sources':[x['id'] for x in hits], 'messages':s['messages']+([answer] if answer else [])}

def decision(s):
    d=s.get('details',{}); v=s['visit']; status=s['call_status']; slot=d.get('preferred_slot'); text=s.get('reply','')+' '+s.get('question','')
    guard=offline_extract(text,status)
    def out(action,reason,human=False,opt_out=False):
        return {'action':action,'reason':reason,'human':human,'opt_out':opt_out,'requested_slot':slot,'messages':s['messages']+[reason]}
    opt=guard.intent=='opt_out' or d.get('intent')=='opt_out'
    if guard.urgent or d.get('urgent'): return out('human_review','Urgent safety concern: stop using appliance; seek qualified help. Hold slot for human review.',True,opt)
    if opt: return out('human_review','Do-not-call recorded; suppress future calls and have human review existing booking.',True,True)
    if s.get('human'): return out('human_review',s['reason'],True)
    if status=='cancelled' or d.get('intent')=='cancel': return out('cancelled','Explicit cancellation releases original slot.')
    if status=='no_answer': return out('human_review','No answer; retain original slot and queue callback review.',True)
    if status=='wrong_key': return out('human_review','Invalid keypad response; retain slot for manual confirmation.',True)
    if d.get('intent')=='not_home': return out('human_review','Customer contradicted confirmation; hold original slot until reschedule is agreed.',True)
    if s.get('question') and not s.get('sources'): return out('human_review','FAQ has no reliable answer; human must respond.',True)
    if d.get('intent')=='unclear' or not all(d.get(k) for k in ('problem','landmark','preferred_slot')): return out('human_review','Missing or ambiguous details; retain original slot and clarify.',True)
    if status=='reschedule' and slot==v['slot']:
        return out('human_review','Requested time matches the original booking. Clarify the new time.',True)
    if slot!=v['slot']:
        if not any((t,slot) not in {(x['technician'],x['slot']) for x in s['schedule']} for t in ('T1','T2','T3')): return out('human_review','Requested slot is full; offer alternatives through human, keep original slot.',True)
        return out('rescheduled','Requested slot is available; move booking and release old slot.')
    return out('confirmed','Customer confirmed and all required details are clear.')

def human_handoff(s):
    return {'messages':s['messages']+['Added to human review queue. Booking on hold.']}

def run_offline(s):
    s=dict(s); s.update(calling(s))
    if s['call_status'] in ('confirmed','reschedule'): s.update(detail(s))
    s.update(decision(s))
    if s['human']: s.update(human_handoff(s))
    return s

def build_graph():
    from langgraph.graph import StateGraph, START, END
    g=StateGraph(State)
    for name,fn in [('calling',calling),('detail',detail),('decision',decision),('human_handoff',human_handoff)]: g.add_node(name,fn)
    g.add_edge(START,'calling')
    g.add_conditional_edges('calling',lambda s:'detail' if s['call_status'] in ('confirmed','reschedule') else 'decision',{'detail':'detail','decision':'decision'})
    g.add_edge('detail','decision')
    g.add_conditional_edges('decision',lambda s:'human' if s['human'] else 'end',{'human':'human_handoff','end':END})
    g.add_edge('human_handoff',END)
    return g.compile()

