"""Plain MQTT cloud worker. No FastAPI/SQLite. Do not run on the ESP32.

Usage: python cloud/forecast_worker.py --broker localhost
Requires stage-1 comparison, stage-2 selection and selected cloud export first.
"""
import argparse,json,sys,datetime
from pathlib import Path
from collections import defaultdict,deque
import numpy as np,pandas as pd,onnxruntime as ort
import paho.mqtt.client as mqtt
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'scripts'))
from prepare_experiment import fcast,V
class ForecastRuntime:
    def __init__(self):
        self.root=R/'models/cloud_selected';self.cfg=json.loads((self.root/'config.json').read_text());self.sessions=[]
        opts=ort.SessionOptions();opts.intra_op_num_threads=1
        for p in self.cfg['files']:self.sessions.append(ort.InferenceSession(str(self.root/p),sess_options=opts,providers=['CPUExecutionProvider']))
        if self.cfg['kind']=='sequence':self.scaler=np.load(self.root/'sequence_scaler.npz')
    def predict(self,records,tz='Asia/Ho_Chi_Minh'):
        if len(records)<80:return None
        df=pd.DataFrame(records).iloc[-80:].copy();df['ts']=pd.to_datetime(df.ts,unit='s',utc=True).dt.tz_convert(tz)
        if not df.ts.diff().iloc[1:].eq(pd.Timedelta(minutes=1)).all():return None
        if not np.isfinite(df[V].to_numpy(float)).all():return None
        feat=fcast(df).iloc[-1].to_numpy('float32')[None]
        kind=self.cfg['kind']
        if kind=='persistence':delta=np.zeros(4,'float32')
        elif kind in ['lightgbm','ridge']:
            z=feat[:,self.cfg['features']]
            values=[s.run(None,{'x':z})[0].reshape(-1) for s in self.sessions];delta=np.concatenate(values)[:4]
        else:
            z=df[V].to_numpy('float32')[-60:].copy();z[:,:3]=np.log1p(np.maximum(z[:,:3],0));z=(z-self.scaler['mean'])/self.scaler['std']
            h=df.ts.iloc[-1].hour+df.ts.iloc[-1].minute/60;clock=np.array([[np.sin(2*np.pi*h/24),np.cos(2*np.pi*h/24)]],dtype='float32')
            delta=self.sessions[0].run(None,{'seq':z[None],'clock':clock})[0][0]*self.scaler['target_scale']
        for i,t in enumerate(self.cfg['target_order']):
            if self.cfg['per_target_policy'][t]=='persistence' or not self.cfg['test_baseline_guard'].get(t,False):delta[i]=0
        now=df.iloc[-1];pred=np.maximum(0,np.array([now.pm25,now.pm25,now.co2,now.co2])+delta)
        ts=int(records[-1]['ts']);return {'schema':'aq-v2','ts':ts,'generated_at':int(datetime.datetime.now(datetime.timezone.utc).timestamp()),'valid_until':ts+180,'horizon_min':[30,60],'pm25':pred[:2].round(2).tolist(),'co2':pred[2:].round(2).tolist(),'model':self.cfg['teacher'],'policy':self.cfg['per_target_policy'],'source_scope':self.cfg['source_scope']}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--broker',default='localhost');ap.add_argument('--port',type=int,default=1883);ap.add_argument('--timezone',default='Asia/Ho_Chi_Minh');a=ap.parse_args();runtime=ForecastRuntime();buffers=defaultdict(lambda:deque(maxlen=80))
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='AI_E9-forecast')
    def connected(c,u,flags,code,props):c.subscribe('aq/+/minute',qos=1)
    def message(c,u,msg):
        try:
            device=msg.topic.split('/')[1];rec=json.loads(msg.payload)
            if not rec.get('ok',{}).get('pms',False) or not rec.get('ok',{}).get('scd',False):return
            buf=buffers[device]
            if buf and int(rec['ts'])<=int(buf[-1]['ts']):return
            if any(v not in rec for v in V):return
            buf.append(rec);out=runtime.predict(list(buf),tz=a.timezone)
            if out:c.publish(f'aq/{device}/forecast',json.dumps(out,allow_nan=False),qos=1,retain=True)
        except (ValueError,KeyError,TypeError) as e:print('Rejected telemetry:',type(e).__name__)
    client.on_connect=connected;client.on_message=message;client.connect(a.broker,a.port);client.loop_forever()
if __name__=='__main__':main()
