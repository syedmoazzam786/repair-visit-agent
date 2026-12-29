import argparse,json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from agent import ROOT,SLOTS,run_offline,build_graph

def seed():
    slots=[(f'T{i}',s) for s in SLOTS for i in range(1,4)][:10]
    return [{'id':f'V{i:02}','customer':f'C{i:02}','technician':t,'slot':s,'status':'pending','date':(datetime.now(timezone(timedelta(hours=5,minutes=30))).date()+timedelta(days=1)).isoformat()} for i,(t,s) in enumerate(slots,1)]
WAIT=[{'customer':f'W{i:02}','priority':i,'available_slots':SLOTS,'opted_in':True} for i in range(1,5)]
BASE='Problem: fridge not cooling; Landmark: near park; '
CASES=[
 ('7','', '', 'human_review'), ('','', '', 'human_review'), ('1','Actually, I will not be home','', 'human_review'),
 ('1',BASE+'Come sometime after lunch, maybe','', 'human_review'), ('3',BASE+'10:00','', 'human_review'),
 ('1','Problem: burning smell; Landmark: near park; 11:00','', 'human_review'), ('1',BASE+'14:00','How much will the repair cost?', 'human_review'),
 ('1','Do not call me again','', 'human_review'), ('1','समस्या: मशीन नहीं चल रही; लैंडमार्क: पार्क के पास; 14:00','', 'confirmed'), ('2','','','cancelled')]

def apply(schedule,v,r):
    old=next(x for x in schedule if x['id']==v['id'])
    if r['action']=='cancelled': schedule.remove(old); return (v['technician'],v['slot'])
    if r['action']=='rescheduled':
        used={(x['technician'],x['slot']) for x in schedule}
        t=next(t for t in ('T1','T2','T3') if (t,r['requested_slot']) not in used)
        old.update(technician=t,slot=r['requested_slot'],status='confirmed'); return (v['technician'],v['slot'])
    old['status']='confirmed' if r['action']=='confirmed' else 'held'
    return None

def simulate(engine, use_llm=False):
    visits=seed(); schedule=[dict(v) for v in visits]; logs=[]; released=[]
    for i,(v,(key,reply,q,expected)) in enumerate(zip(visits,CASES),1):
        r=engine({'visit':v,'key':key,'reply':reply,'question':q,'schedule':[dict(x) for x in schedule],'use_llm':use_llm})
        free=apply(schedule,v,r)
        if free: released.append(free)
        logs.append({k:r.get(k) for k in ('call_responses','messages','details','answer','sources','action','reason','human','opt_out','requested_slot')}|{'visit_id':v['id'],'customer':v['customer'],'reply':reply,'question':q,'case':i,'expected':expected,'passed':r['action']==expected})
    remaining=[dict(w) for w in WAIT]; promoted=[]
    for tech,slot in released:
        if any((x['technician'],x['slot'])==(tech,slot) for x in schedule): continue
        w=next((w for w in remaining if w['opted_in'] and slot in w['available_slots']),None)
        if w:
            remaining.remove(w); row={'id':'P'+w['customer'],'customer':w['customer'],'technician':tech,'slot':slot,'date':visits[0]['date'],'status':'waitlist_confirmed'}
            schedule.append(row); promoted.append(row|{'reason':'Released slot offered to first eligible, mock pre-consenting waiting customer.'})
    assert len({(x['date'],x['technician'],x['slot']) for x in schedule})==len(schedule)
    return {'visits':visits,'logs':logs,'schedule':sorted(schedule,key=lambda x:(x['technician'],x['slot'])),'promotions':promoted,'remaining_waitlist':remaining}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--offline',action='store_true'); p.add_argument('--llm',action='store_true'); p.add_argument('--db',action='store_true'); args=p.parse_args()
    if args.offline and args.llm: p.error('--offline and --llm are mutually exclusive')
    if not args.offline:
        from dotenv import load_dotenv
        load_dotenv(); engine=build_graph().invoke
    else: engine=run_offline
    result=simulate(engine,args.llm)
    path=ROOT/('offline_demo.json' if args.offline else 'graph_demo.json'); path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for row in result['logs']: print(f"Case {row['case']:2}: {row['action']:16} {'PASS' if row['passed'] else 'FAIL'} | {row['reason']}")
    if not all(row['passed'] for row in result['logs']): raise AssertionError('Scenario mismatch')
    print('Waitlist promotions:',result['promotions']); print('Saved:',path)
    if args.db:
        from storage import persist
        persist(result)
    if not args.offline:
        from langchain_core.tracers.langchain import wait_for_all_tracers
        wait_for_all_tracers()
if __name__=='__main__': main()
