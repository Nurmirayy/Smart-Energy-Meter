"""Export experiment tables/plots without inventing readings or latency."""
from __future__ import annotations
import csv
import json
from pathlib import Path
import pandas as pd
from o52_core import ROOT, connect, init_db, load_config


def metrics(rows: pd.DataFrame):
    tp=int(((rows.expected_alarm==1)&(rows.observed_alarm==1)).sum())
    fp=int(((rows.expected_alarm==0)&(rows.observed_alarm==1)).sum())
    fn=int(((rows.expected_alarm==1)&(rows.observed_alarm==0)).sum())
    tn=int(((rows.expected_alarm==0)&(rows.observed_alarm==0)).sum())
    precision=tp/(tp+fp) if tp+fp else None
    recall=tp/(tp+fn) if tp+fn else None
    f1=(2*precision*recall/(precision+recall) if precision+recall else 0.0) if precision is not None and recall is not None else None
    return dict(n=len(rows),TP=tp,FP=fp,FN=fn,TN=tn,precision=precision,recall=recall,f1=f1)


def main():
    config=load_config()
    out=ROOT/"results";out.mkdir(exist_ok=True)
    with connect(config["database_path"]) as db:
        init_db(db)
        tables=["snapshots","events","collector_log","experiment_sessions","reference_readings","ground_truth"]
        df={t:pd.read_sql_query(f"SELECT * FROM {t}",db) for t in tables}
    for t,frame in df.items():frame.to_csv(out/f"{t}.csv",index=False,encoding="utf-8-sig")
    result={"real_observations_only":True,"snapshots":len(df['snapshots']),
            "events":len(df['events']),"collector_issues":len(df['collector_log'])}
    if not df['reference_readings'].empty:
        r=df['reference_readings'].copy()
        r['absolute_error']=(r['ina219_value']-r['reference_value']).abs()
        r['percent_error']=r.apply(lambda x:100*x['absolute_error']/abs(x['reference_value']) if abs(x['reference_value'])>1e-9 else float('nan'),axis=1)
        r.to_csv(out/'accuracy_errors.csv',index=False,encoding="utf-8-sig")
        result['reference_MAE_by_channel_metric']={
            f'{c}/{m}':float(g.absolute_error.mean())
            for (c,m),g in r.groupby(['channel','metric'])}
    if not df['ground_truth'].empty:
        result['alerts']=metrics(df['ground_truth'])
    faults=df['events'][df['events']['code'].str.startswith(('MOTOR_OVER','MOTOR_UNDER','LED_POLICY_','MOTOR_SENSOR_','LED_SENSOR_','SENSOR_READ_'),na=False)] if not df['events'].empty else pd.DataFrame()
    if not faults.empty:
        valid=faults[faults['software_shutdown_us'].notna()]
        if not valid.empty:
            result['software_command_shutdown_us']={
                'note':'From detection condition to ESP32 stop output calls, NOT physical cutoff / sensor event latency',
                'count':len(valid),'mean':float(valid['software_shutdown_us'].mean()),
                'p95':float(valid['software_shutdown_us'].quantile(.95))}
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Wrote verified exports to',out)
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
