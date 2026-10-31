"""Observe public page schemas and preserve signature assets separately from art."""
from urllib.parse import urljoin, unquote
from html_tree import Tree, Node

ALIASES={'年龄':'age','年齡':'age','性别':'gender','性別':'gender','种族':'race','種族':'race',
         '兵种':'class','兵種':'class','身高':'height','配音':'cv','声优':'cv','角色故事':'biography','实装日期':'release_date'}


def inspect_page(html, page_url, learned_mapping=None):
    tree=Tree(html)
    mappings=dict(ALIASES);mappings.update(learned_mapping or {})
    schemas=[];fields={};signatures={}
    for i,table in enumerate(tree.root.descendants('table')):
        headings=list(dict.fromkeys(n.text.strip() for n in table.descendants('th') if n.text.strip()))
        if not headings:continue
        relevant=[h for h in headings if h in mappings]
        if not relevant:continue
        summary=dict(table_index=i,headers=headings,recognized_headers=relevant,empty_fields=[],
                     field_mapping={h:mappings[h] for h in relevant},variant_scope='待判断具体稀有度/形态')
        schemas.append(summary)
        for row in table.descendants('tr'):
            cells=[n for n in row.children if isinstance(n,Node) and n.tag in ('th','td')]
            if len(cells)>=2 and cells[0].text.strip() in mappings:
                key=cells[0].text.strip()
                if not cells[1].text.strip():summary['empty_fields'].append(key)
                # Story remains in the page text; avoid duplicating large prose in fact columns.
                if mappings[key]!='biography':fields.setdefault(key,cells[1].text.strip())
    for im in tree.root.descendants('img'):
        caption=im.attrs.get('alt','')
        src=im.attrs.get('data-src') or im.attrs.get('src','')
        if not any(w in unquote(caption+' '+src).casefold() for w in ('签名','簽名','signature')):continue
        original=urljoin(page_url,src)
        # MediaWiki's thumbnail path embeds the original hashed filename.
        if '/thumb/' in original:original=original.replace('/thumb/','/',1).rsplit('/',1)[0]
        parent=im.parent
        file_page=urljoin(page_url,parent.attrs.get('href','')) if parent and parent.tag=='a' else page_url
        signatures.setdefault(original,dict(url=original,file_page=file_page,caption=caption,role='character-signature',verified=False,
            author='unknown',license='unknown',supports=['character-specific signature/lettering'],
            does_not_support=['full-body proportions','costume','default painting style'],retention='auxiliary-keep-original'))
    found={h:mappings[h] for schema in schemas for h in schema['recognized_headers']}
    return dict(profile_fields=fields,signature_images=list(signatures.values()),findings=dict(
        tables=schemas,field_mapping=found,signature_count=len(signatures),
        image_roles=['character-signature'] if signatures else [],
        repeated_profile_tables=len(schemas)>1,
        review_status='schema-observed-needs-ai-review',
        next_rules=['重复资料表先判断稀有度/形态，不自动视为不同人物','签名图独立于立绘保存，不套用全身图像素门槛']))
