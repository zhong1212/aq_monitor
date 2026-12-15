import copy
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'cloud'))
from team_contract import FORECAST_TOPIC, SENSOR_TOPIC, STATUS_TOPIC, MinuteBuffer, forecast_payload, normalize_minute


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.sample={'ts':'2026-12-15T13:15:00+07:00','pm1':8,'pm25':14,'pm10':21,'co2':912,'temp':27,'rh':63,'flags':{'pms_ok':True,'scd_ok':True}}

    def test_topics_match_common_header(self):
        header=(ROOT.parent/'common/include/aq_topics.h').read_text(encoding='utf-8')
        for macro,value in [('AQ_TOPIC_SENSOR_MINUTE',SENSOR_TOPIC),('AQ_TOPIC_FORECAST',FORECAST_TOPIC)]:
            self.assertEqual(re.search(r'#define\s+'+macro+r'\s+"([^"]+)"',header).group(1),value)
        self.assertEqual(STATUS_TOPIC,'aq/sys/ai_service')

    def test_iso_and_flags_are_normalized(self):
        r=normalize_minute(json.dumps(self.sample))
        self.assertEqual(r['ts'],int(datetime.fromisoformat(self.sample['ts']).timestamp()))
        self.assertEqual(r['ok'],{'pms':True,'scd':True})

    def test_naive_and_numeric_time_rejected(self):
        for stamp in ['2026-12-15T13:15:00',1234]:
            r=copy.deepcopy(self.sample);r['ts']=stamp
            with self.subTest(stamp=stamp),self.assertRaises(ValueError):normalize_minute(r)

    def test_bad_sensor_flags_rejected(self):
        for flags in [{},{'pms_ok':False,'scd_ok':True},{'pms_ok':1,'scd_ok':True}]:
            r=copy.deepcopy(self.sample);r['flags']=flags
            with self.subTest(flags=flags),self.assertRaises(ValueError):normalize_minute(r)

    def test_missing_boolean_and_nonfinite_metrics_rejected(self):
        for value in [None,True,'12',float('nan'),float('inf')]:
            r=copy.deepcopy(self.sample);r['pm25']=value
            with self.subTest(value=value),self.assertRaises(ValueError):normalize_minute(r)

    def test_physical_ranges(self):
        for key,value in [('pm25',-1),('co2',-1),('rh',101)]:
            r=copy.deepcopy(self.sample);r[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):normalize_minute(r)

    def test_duplicate_and_old_samples_not_counted(self):
        q=MinuteBuffer();self.assertTrue(q.push({'ts':100}))
        self.assertFalse(q.push({'ts':100}));self.assertFalse(q.push({'ts':40}))
        self.assertEqual(len(q.records),1)

    def test_gap_restarts_warmup(self):
        q=MinuteBuffer();q.push({'ts':100});q.push({'ts':160});q.push({'ts':280})
        self.assertEqual([r['ts'] for r in q.records],[280])

    def test_ring_limited_to_80_minutes(self):
        q=MinuteBuffer()
        for i in range(90):q.push({'ts':100+60*i})
        self.assertEqual(len(q.records),80);self.assertEqual(q.records[0]['ts'],700)

    def test_forecast_iso_and_no_invented_probability(self):
        p={'ts':100,'generated_at':100,'valid_until':280,'horizon_min':[30,60],'pm25':[14,18],'co2':[900,1000]}
        r=forecast_payload(p)
        self.assertTrue(r['ts'].endswith('+07:00'));self.assertEqual(r['pm25'],[14,18])
        self.assertNotIn('p_exceed',r);self.assertFalse(r['calibrated_p_exceed_available'])
        p['pm25']=[float('nan'),18]
        with self.assertRaises(ValueError):forecast_payload(p)


if __name__=='__main__':unittest.main()
