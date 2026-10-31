"""Resolve Sdorica's labelled progression tabs before selecting character art."""
from urllib.parse import urljoin
from html_tree import Tree, Node

STAGES={'一阶':1,'二阶':2,'三阶':3}


def sdorica_variants(html,page_url,character_name,allowed_stages=(1,3)):
    root=Tree(html).root
    container=next((n for n in root.descendants('div') if n.attrs.get('id')=='roleDetails'),None)
    if container is None:raise ValueError('Missing roleDetails; inspect layout before assigning stages')
    nav=next((n for n in container.children if isinstance(n,Node) and n.tag=='ul'),None)
    labels=[n.text.strip() for n in nav.children if isinstance(n,Node) and n.tag=='li'] if nav else []
    panels=[n for n in container.children if isinstance(n,Node) and 'tab_con' in n.attrs.get('class','').split()]
    if len(labels)!=len(panels):raise ValueError('Progression tab labels do not align; do not infer stage from image order')
    result=[]
    for label,panel in zip(labels,panels):
        stage=STAGES.get(label)
        seen=set()
        for im in panel.descendants('img'):
            caption=im.attrs.get('alt','')
            if not caption.startswith('立绘-'+character_name+'-'):continue
            url=urljoin(page_url,im.attrs.get('data-src') or im.attrs.get('src',''))
            if '/thumb/' in url:url=url.replace('/thumb/','/',1).rsplit('/',1)[0]
            if url in seen:continue
            seen.add(url)
            result.append(dict(character_name=character_name,caption=caption,url=url,page_url=page_url,
                progression=dict(kind='共鸣阶',stage=stage,label=label,variant_label=caption.removeprefix('立绘-'+character_name+'-').removesuffix('.png'),
                                 evidence='roleDetails中的明确页签标签',scope='Sdorica此来源，非其他游戏通用阶段规则'),
                reference_eligible=stage in allowed_stages,
                exclusion_reason='' if stage in allowed_stages else '当前只使用一阶和三阶；二阶/技能书/造型书未启用'))
    return result
