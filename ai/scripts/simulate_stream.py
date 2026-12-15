"""Replay a frozen fixture, or make clearly labelled functional test stimuli.
Default writes JSONL only. MQTT publishing requires --broker supplied by operator.
"""
import argparse,json,time
import numpy as np
from model_utils import R
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--scenario',choices=['recorded','pm','co2','heat','sensor_fault'],default='recorded');ap.add_argument('--broker');ap.add_argument('--port',type=int,default=1883);ap.add_argument('--interval',type=float,default=60);a=ap.parse_args()
    records=[json.loads(s) for s in (R/'data/replay/dalton_minute_fixture.jsonl').read_text().splitlines()]
    for i,r in enumerate(records):
        r['scenario']=a.scenario;r['simulated']=a.scenario!='recorded'
        if i>=70:
            k=i-69
            if a.scenario=='pm':
                for v,m in [('pm1',.7),('pm25',1),('pm10',1.1)]:r[v]+=k*10*m
            elif a.scenario=='co2':r['co2']+=k*70
            elif a.scenario=='heat':r['temp']+=k*.6
            elif a.scenario=='sensor_fault':r['ok']['pms']=False;r['pm25']=None
    out=R/'data/replay'/f'{a.scenario}.jsonl';out.write_text('\n'.join(json.dumps(r,allow_nan=False) for r in records),encoding='utf-8');print('WROTE',out)
    if a.broker:
        import paho.mqtt.client as mqtt
        c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='AI_E9-simulator');c.connect(a.broker,a.port);c.loop_start()
        try:
            for r in records:c.publish('aq/AI_E9-replay/minute',json.dumps(r,allow_nan=False),qos=1).wait_for_publish();time.sleep(max(0,a.interval))
        finally:c.loop_stop();c.disconnect()
if __name__=='__main__':main()
