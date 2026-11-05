"""Add site-level search entries while retaining legacy per-work source IDs."""
import argparse
from lore import Library


def register(lib):
    rows = [
        ('site-moegirl','萌娘百科','https://zh.moegirl.org.cn/',['moegirl']),
        ('site-hoyowiki','HoYoWiki','https://wiki.hoyolab.com/',['genshin-hoyowiki']),
        ('site-biligame','哔哩哔哩游戏百科','https://wiki.biligame.com/',['sdorica-wiki']),
        ('site-genshin-fandom','原神 Wiki · Fandom','https://genshin-impact.fandom.com/',['genshin-fandom-zh']),
        ('site-fireemblemwiki','Fire Emblem Wiki','https://fireemblemwiki.org/',['echoes-wiki-full','echoes-work-library-v2']),
        ('site-serenes','Serenes Forest','https://serenesforest.net/',['echoes-serenes']),
        ('site-jojowiki','JoJo Wiki','https://jojowiki.com/',['shark-jojo-wiki']),
        ('site-wikipedia-zh','中文维基百科','https://zh.wikipedia.org/',['wikipedia-zh']),
    ]
    old={s['id']:s for s in lib.sources()}
    result=[]
    for n,(sid,name,home,aliases) in enumerate(rows,1):
        if sid in old or not any(a in old for a in aliases):continue
        upstream=[old[a] for a in aliases if a in old]
        available=any(s['enabled'] for s in upstream)
        user_provided=any(s['user_provided'] for s in upstream)
        notes='跨项目网站搜索入口。先按用户指定作品搜索，再进入词条；网站启用不等于某作品或画风已选用。历史采集配置：'+', '.join(aliases)
        if 'fandom' in sid:notes+='。已知访问限制：此前网页工具报告robots限制，未取得Fandom正文；启用不代表已解决访问。'
        result.append(lib.set_source(dict(id=sid,name=name,kind='public-web',endpoint=home,
            site_url=home,scope='site',enabled=available,text_priority=n,image_priority=n,
            user_provided=user_provided,provided_url=home if user_provided else '',notes=notes)))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--db',required=True);args=p.parse_args()
    result=register(Library(args.db));print('Registered',len(result),'website entries; legacy records preserved')
