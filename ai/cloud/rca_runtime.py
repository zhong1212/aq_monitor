"""Cloud-side RCA callable. Routes no messages and controls no hardware."""
import sys,json
from pathlib import Path
import numpy as np,pandas as pd,joblib
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'scripts'))
from prepare_experiment import rca,CAUSES
from train_rca_candidates import rules
class RcaRuntime:
    def __init__(self):
        self.cfg=json.loads((R/'reports/rca_selection.json').read_text());self.names=json.loads((R/'data/experiment/feature_names.json').read_text())['rca']
        self.bundle=None
        if self.cfg['winner']!='Rules':self.bundle=joblib.load(R/'models/stage1_candidates/rca'/(self.cfg['winner'].lower()+'.joblib'))
    def predict(self,records,*,active_alert=False,min_confidence=.6):
        if len(records)<80:return {'ready':False,'need_min':80-len(records)}
        if not active_alert:return {'ready':True,'cause':'khong_ro','confidence':0.0,'confidence_kind':'no_active_alert','evidence':[],'model':self.cfg['winner']}
        df=pd.DataFrame(records[-80:]);df['ts']=pd.to_datetime(df.ts,unit='s',utc=True)
        if not df.ts.diff().iloc[1:].eq(pd.Timedelta(minutes=1)).all():return {'ready':False,'reason':'gap'}
        x=rca(df).iloc[-1].to_numpy('float32')[None]
        if not np.isfinite(x).all():return {'ready':False,'reason':'invalid_feature'}
        if self.bundle is None:
            cid=int(rules(x)[0]);conf=float(cid!=6);kind='rule_match_not_probability'
        else:
            pr=self.bundle['model'].predict_proba(x)[0];j=int(pr.argmax());cid=self.bundle['active'][j];conf=float(pr[j]);kind='uncalibrated_model_probability'
            if conf<min_confidence:cid=6
        if cid not in self.cfg['active_class_ids']:cid=6
        units=['x','x','ratio','ppm/min','C','%RH','ug/m3','ug/m3','ug/m3','ppm','C','%RH','ug/m3','ug/m3','ug/m3','ppm','ppm','ppm','C','%RH','ug/m3']
        evidence=[{'feature':self.names[i],'value':float(x[0,i]),'unit':units[i]} for i in [0,1,2,3,4,5]]
        return {'ready':True,'cause':CAUSES[cid],'confidence':conf,'confidence_kind':kind,'evidence':evidence,'model':self.cfg['winner'],'supported_classes':[CAUSES[i] for i in self.cfg['active_class_ids']]}
