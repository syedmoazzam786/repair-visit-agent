"""Run after demo.py --db against the disposable repair_mock dataset."""
import os
import json
import psycopg
from pymongo import MongoClient
from dotenv import load_dotenv
from agent import ROOT

load_dotenv()
expected = json.loads((ROOT/'graph_demo.json').read_text(encoding='utf8'))
with psycopg.connect(os.environ['POSTGRES_DSN']) as db:
    db.execute("SET LOCAL search_path TO repair_mock")
    db.execute("SET LOCAL TIME ZONE 'Asia/Kolkata'")
    rows = db.execute("""SELECT technician_id, to_char(slot,'HH24:MI'), visit_id, status
                         FROM final_schedule WHERE visit_date=CURRENT_DATE+1
                         ORDER BY technician_id, slot""").fetchall()
    assert rows == [(r['technician'], r['slot'], r['id'], r['status']) for r in expected['schedule']]
    assert db.execute("SELECT id FROM customers WHERE do_not_call").fetchall() == [('C08',)]
    assert db.execute("SELECT count(*) FROM call_responses").fetchone()[0] == 10
    try:
        with db.transaction():
            db.execute("""INSERT INTO final_schedule
                          SELECT 'V10', technician_id, visit_date, slot, 'confirmed'
                          FROM final_schedule WHERE visit_id='PW01'""")
    except psycopg.errors.UniqueViolation as error:
        print("Duplicate rejected by", error.diag.constraint_name)
    else:
        raise AssertionError("Duplicate reservation accepted")
    print("Schedule matches all ten reservations:", rows)
with MongoClient(os.environ['MONGO_URI'], serverSelectionTimeoutMS=8000) as client:
    logs = client.repair_demo.call_logs
    ids = sorted(doc['_id'] for doc in logs.find({'human': True}, {'_id':1}))
    assert ids == [f'V{i:02}' for i in range(1,9)]
    assert logs.find_one({'_id':'V06'})['details']['urgent']
    assert logs.count_documents({}) == 10
    print('Human queue verified:', ids)

