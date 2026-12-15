"""Canonical artist records shared by packs; aliases never duplicate a biography."""
import json
import re
import unicodedata


def alias_key(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value)).casefold()


class Artists:
    def __init__(self, db):
        self.db = db
        db.executescript('''
        CREATE TABLE IF NOT EXISTS artists(id TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS artist_aliases(alias TEXT PRIMARY KEY, artist_id TEXT NOT NULL REFERENCES artists(id));
        CREATE TABLE IF NOT EXISTS pack_artists(
            pack_id TEXT NOT NULL REFERENCES packs(id) ON DELETE CASCADE,
            artist_id TEXT NOT NULL REFERENCES artists(id), role TEXT NOT NULL, scope TEXT NOT NULL,
            PRIMARY KEY(pack_id,artist_id));
        ''')

    def put(self, artist):
        aid=artist.get('id','')
        name=artist.get('name','')
        aliases=artist.get('aliases',[])
        if not isinstance(aid,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',aid) or not isinstance(name,str) or not name.strip():
            raise ValueError('画师需要稳定ID和姓名')
        if not isinstance(aliases,list) or len(aliases)>40 or any(not isinstance(a,str) or not a.strip() or len(a)>120 for a in aliases):
            raise ValueError('画师别名需为短文本列表')
        romanized=artist.get('romanized','')
        if not isinstance(romanized,str) or len(romanized)>120 or len(name)>120:
            raise ValueError('画师姓名过长或格式无效')
        all_names=list(dict.fromkeys([name.strip(),*([romanized] if romanized else []),*aliases]))
        keys=[alias_key(a) for a in all_names]
        with self.db:
            found={r[0] for key in keys for r in self.db.execute('SELECT artist_id FROM artist_aliases WHERE alias=?',(key,))}
            old=self.db.execute('SELECT body FROM artists WHERE id=?',(aid,)).fetchone()
            if old:found.add(aid)
            if len(found)>1:
                raise ValueError('画师别名关联到多个已有画师，请先核对身份')
            canonical=next(iter(found),aid)
            existing=self.db.execute('SELECT body FROM artists WHERE id=?',(canonical,)).fetchone()
            if existing:
                body=json.loads(existing[0])
                body['aliases']=list(dict.fromkeys([*body.get('aliases',[]),*all_names]))
            else:
                body={k:artist[k] for k in ('id','name','romanized','source_url','credit_note') if k in artist}
                body.update(id=canonical,aliases=all_names)
            self.db.execute('INSERT INTO artists VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(canonical,json.dumps(body,ensure_ascii=False)))
            for key in keys:self.db.execute('INSERT OR IGNORE INTO artist_aliases VALUES(?,?)',(key,canonical))
        return body

    def link(self,pid,artist,role='角色设计／主要原画',scope='资料库主画风；逐图署名另行核实'):
        if not isinstance(role,str) or not isinstance(scope,str) or len(role)>300 or len(scope)>1000:
            raise ValueError('画师职责/署名范围格式无效')
        body=self.put(artist)
        with self.db:self.db.execute('INSERT INTO pack_artists VALUES(?,?,?,?) ON CONFLICT(pack_id,artist_id) DO UPDATE SET role=excluded.role,scope=excluded.scope',(pid,body['id'],role,scope))
        return body

    def for_pack(self,pid):
        return [dict(json.loads(body),role=role,scope=scope) for body,role,scope in self.db.execute(
            'SELECT a.body,p.role,p.scope FROM pack_artists p JOIN artists a ON a.id=p.artist_id WHERE p.pack_id=? ORDER BY a.id',(pid,))]

    def tags(self,tags,artists):
        artist_keys={alias_key(a) for artist in artists for a in [artist['name'],artist.get('romanized',''),*artist.get('aliases',[])] if a}
        result=[];seen=set()
        for tag in tags:
            key=alias_key(tag)
            plain=key.removeprefix('画师:')
            if plain in artist_keys:continue
            if key not in seen:result.append(tag);seen.add(key)
        for artist in artists:
            label='画师：'+artist['name']+('（'+artist['romanized']+'）' if artist.get('romanized') else '')
            if alias_key(label) not in seen:result.append(label);seen.add(alias_key(label))
        return result
