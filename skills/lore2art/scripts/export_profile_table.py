"""Flatten profile facts into reader-facing columns; keep original JSON intact."""
import argparse
import csv
import json
from pathlib import Path


def text(value):
    if value is None:return ''
    if isinstance(value,list):return ' / '.join(text(v) for v in value)
    if isinstance(value,dict):return '; '.join(f'{k}: {text(v)}' for k,v in value.items())
    return str(value)


def human_rows(records):
    rows=[]
    for i,r in enumerate(records,1):
        p=r.get('profile',{});facts=p.get('facts',r.get('raw_fields',{}).get('source_fields',{}));c=r.get('classification',{})
        def fact(*names):return next((text(facts[n]) for n in names if facts.get(n) is not None),'')
        im=r.get('image') or {};cv=p.get('cv',{})
        gender=fact('Gender','性别','性別')
        gender={'Male':'男','Female':'女'}.get(gender,gender)
        row={'序号':r.get('number',i),'英文名':r.get('english_name',r.get('title','')),'中文名':r.get('chinese_name',''),
             '年龄（来源原值）':fact('Age','年龄','年齡'),'性别':gender,'种族（来源原值）':fact('Race','种族','種族'),
             '国籍（来源原值）':fact('Nationality','国籍','國籍'),'兵种':text(r.get('class_info')) or fact('Starting class','兵种','兵種'),
             '身高cm':r.get('height_cm') if r.get('height_cm') is not None else '',
             '可用武器（兵种推导）':text(r.get('weapons','')),'检索摘要':r.get('short_summary',''),
             '人物介绍':p.get('personality_motivation',r.get('text','')),
             '条件后日谈':'\n'.join(e['condition']+'：'+e['summary'] for e in p.get('endings',[])),
             '日语CV':cv.get('ja','未核实'),'叙事角色初分':c.get('narrative_role',''),'阵营/同行队伍':c.get('faction') or '未核实',
             '道德立场状态':c.get('moral_position',''),'画师状态':c.get('artist') or c.get('artist_status','未核实'),
             '原生画风候选':'是，仍须实际判断' if c.get('native_to_work') else '否/未核实',
             '立绘文件':im.get('file',''),'像素':f"{im['width']}x{im['height']}" if im else '',
             '签名图':text([a.get('file',a.get('url','')) for a in r.get('auxiliary_assets',[]) if a.get('role')=='character-signature']),
             '资料来源':r.get('sources',{}).get('profile',r.get('page_url','')),'图片来源':im.get('source_url',''),
             '资料完备状态':p.get('coverage','')}
        rows.append(row)
    return rows


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('input',type=Path);a.add_argument('output',type=Path);a.add_argument('--rows-json',type=Path)
    args=a.parse_args();rows=human_rows(json.loads(args.input.read_text(encoding='utf-8')))
    if not rows:raise ValueError('No profile rows to export')
    with args.output.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    if args.rows_json:args.rows_json.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Exported {len(rows)} profiles with {len(rows[0])} separate columns')

if __name__=='__main__':main()
