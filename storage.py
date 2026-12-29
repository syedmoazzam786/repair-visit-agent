"""Demo database persistence. Dedicated local mock databases only."""
import os
from agent import ROOT
from demo import WAIT

def persist(result):
    import psycopg
    from pymongo import MongoClient
    from dotenv import load_dotenv
    load_dotenv()
    with psycopg.connect(os.environ['POSTGRES_DSN']) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE SCHEMA IF NOT EXISTS repair_mock")
            cur.execute("SET LOCAL search_path TO repair_mock")
            cur.execute("SET LOCAL TIME ZONE 'Asia/Kolkata'")
            cur.execute((ROOT/'schema.sql').read_text())
            # Reset the dedicated demo dataset only. Never use a production DSN.
            cur.execute('TRUNCATE final_schedule,call_responses,visits,waiting_list,customers,technicians')
            for t in ('T1','T2','T3'): cur.execute('INSERT INTO technicians VALUES (%s)',(t,))
            for v in result['visits']:
                cur.execute('INSERT INTO customers(id) VALUES (%s)',(v['customer'],))
                cur.execute('INSERT INTO visits VALUES (%s,%s,%s,%s,%s)',(v['id'],v['customer'],v['technician'],v['date'],v['slot']))
            promoted={x['customer'] for x in result['promotions']}
            for w in WAIT:
                cur.execute('INSERT INTO customers(id) VALUES (%s)',(w['customer'],))
                cur.execute('INSERT INTO waiting_list VALUES (%s,%s,%s,%s)',(w['customer'],w['priority'],'promoted' if w['customer'] in promoted else 'waiting',w['opted_in']))
            for x in result['promotions']:
                cur.execute('INSERT INTO visits VALUES (%s,%s,%s,%s,%s)',(x['id'],x['customer'],x['technician'],x['date'],x['slot']))
            for x in result['logs']:
                if x['opt_out']: cur.execute('UPDATE customers SET do_not_call=true WHERE id=%s',(x['customer'],))
                for a in x['call_responses']:
                    cur.execute('INSERT INTO call_responses VALUES (%s,%s,%s,%s)',(x['visit_id'],a['attempt'],a['key'],a['status']))
            for x in result['schedule']:
                cur.execute('INSERT INTO final_schedule VALUES (%s,%s,%s,%s,%s)',(x['id'],x['technician'],x['date'],x['slot'],x['status']))
            cur.execute('SELECT technician_id,slot,visit_id,status FROM final_schedule WHERE visit_date=CURRENT_DATE+1 ORDER BY technician_id,slot')
            print('PostgreSQL schedule:',cur.fetchall())
    with MongoClient(os.environ['MONGO_URI'],serverSelectionTimeoutMS=5000) as client:
        coll=client.repair_demo.call_logs
        for log in result['logs']: coll.replace_one({'_id':log['visit_id']},{'_id':log['visit_id'],**log},upsert=True)
        print('Saved Mongo document:',coll.find_one({'_id':'V06'}))
        print('Human queue:',list(coll.find({'human':True},{'visit_id':1,'reason':1,'_id':0})))
