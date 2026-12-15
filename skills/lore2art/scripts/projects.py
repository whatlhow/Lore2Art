"""Per-creation source scope and inspectable records of actual generation inputs."""
import hashlib
import json
from pathlib import Path
import re
import shutil
from datetime import datetime, timezone
import zipfile

from png_metadata import embed_reference_metadata, reference_metadata


class Projects:
    def __init__(self,lib):
        self.lib=lib;self.db=lib.db
        self.root=lib.path.parent/('projects' if lib.path.name=='library.sqlite' else 'projects-'+lib.path.stem)
        self.db.execute('CREATE TABLE IF NOT EXISTS creation_projects(id TEXT PRIMARY KEY, body TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS creation_context(id INTEGER PRIMARY KEY CHECK(id=1), active_id TEXT)')
        self.db.execute('INSERT OR IGNORE INTO creation_context VALUES(1,NULL)');self.db.commit()

    def all(self):
        return [json.loads(r[0]) for r in self.db.execute('SELECT body FROM creation_projects ORDER BY rowid DESC')]

    def get(self,pid):
        row=self.db.execute('SELECT body FROM creation_projects WHERE id=?',(pid,)).fetchone()
        if not row:raise ValueError('创作项目不存在')
        return json.loads(row[0])

    def active(self):
        pid=self.db.execute('SELECT active_id FROM creation_context WHERE id=1').fetchone()[0]
        return self.get(pid) if pid else None

    def summaries(self):
        return [{'id':p['id'],'title':p['title'],'work':p.get('work',''),'updated_at':p.get('updated_at'),
                 'generation_count':len(p.get('events',[])),'asset_count':len(p.get('assets',[]))} for p in self.all()]

    def context(self):
        p=self.active()
        return {k:p.get(k) for k in ('id','title','work','source_ids','source_order')} if p else None

    def save(self,body):
        pid=body.get('id','')
        if not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',pid):raise ValueError('项目需要稳定ID')
        body=dict(body,updated_at=datetime.now(timezone.utc).isoformat())
        self.db.execute('INSERT INTO creation_projects VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(pid,json.dumps(body,ensure_ascii=False)))
        self.db.commit();folder=self.root/pid;folder.mkdir(parents=True,exist_ok=True)
        (folder/'project.json').write_text(json.dumps(body,ensure_ascii=False,indent=2),encoding='utf-8')
        return body

    def create(self,body):
        if any(p['id']==body.get('id') for p in self.all()):raise ValueError('项目ID已存在')
        if not isinstance(body.get('title'),str) or not body['title'].strip():raise ValueError('需要项目名称')
        ids=body.get('source_ids',[])
        if not isinstance(ids,list) or any(not isinstance(x,str) for x in ids):raise ValueError('项目来源需要ID列表')
        valid={s['id'] for s in self.lib.sources()}
        if set(ids)-valid:raise ValueError('项目包含尚未登记的来源')
        result=dict(body,source_ids=list(dict.fromkeys(body.get('source_ids',[]))),source_order={},events=[],assets=[],
                    active_pack_ids=body.get('active_pack_ids',[]),foundation_pack_ids=body.get('foundation_pack_ids',[]))
        return self.save(result)

    def activate(self,pid):
        from packs import Packs
        target=self.get(pid);packs=Packs(self.lib);plan=packs.reference_plan();old=self.active()
        if old and old['id']!=pid:self.save(dict(old,active_pack_ids=plan['active_pack_ids'],foundation_pack_ids=plan['foundation_pack_ids']))
        valid={p['id'] for p in packs.list()}
        packs.set_selection([x for x in target.get('active_pack_ids',[]) if x in valid],
                            [x for x in target.get('foundation_pack_ids',[]) if x in valid],plan['revision'],sync_project=False)
        self.db.execute('UPDATE creation_context SET active_id=? WHERE id=1',(pid,));self.db.commit()
        return self.get(pid)

    def set_source(self,sid,enabled):
        if type(enabled) is not bool:raise ValueError('来源选用需要布尔值')
        project=self.active()
        if not project:raise ValueError('先选择创作项目')
        if not any(s['id']==sid for s in self.lib.sources()):raise ValueError('来源不存在')
        ids=[x for x in project['source_ids'] if x!=sid]
        if enabled:ids.append(sid)
        return self.save(dict(project,source_ids=ids))

    def delete(self,pid):
        """Permanently remove one project's records and managed folder, never shared inputs."""
        if not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',pid):raise ValueError('无效项目ID')
        self.get(pid)
        root=self.root.resolve();folder=self.root/pid
        if folder.is_symlink() or (hasattr(folder,'is_junction') and folder.is_junction()) or folder.resolve().parent!=root:
            raise ValueError('项目路径不安全，未删除')
        if folder.exists():
            for child in folder.rglob('*'):
                if child.is_symlink() or (hasattr(child,'is_junction') and child.is_junction()):raise ValueError('项目包含链接，未删除')
        recipes=[]
        for rid,version,body in self.db.execute("SELECT id,version,body FROM records WHERE kind='recipe'"):
            if json.loads(body).get('project_id')==pid:recipes.append((rid,version))
        active=(self.active() or {}).get('id')==pid
        with self.db:
            if folder.exists():shutil.rmtree(folder)
            self.db.executemany("DELETE FROM records WHERE kind='recipe' AND id=? AND version=?",recipes)
            self.db.execute('DELETE FROM creation_projects WHERE id=?',(pid,))
            if active:
                self.db.execute('UPDATE creation_context SET active_id=NULL WHERE id=1')
                exists=self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reference_policy'").fetchone()
                if exists:self.db.execute("UPDATE reference_policy SET active_ids='[]',foundation_ids='[]',revision=revision+1 WHERE id=1")
        return dict(deleted=pid,files_deleted=True,was_active=active)

    def order_sources(self,purpose,ids):
        project=self.active();order=project.get('source_order',{})
        return self.save(dict(project,source_order=dict(order,**{purpose:ids})))

    def record_event(self,pid,event):
        project=self.get(pid);assets={a['sha256']:a for a in project['assets']};folder=self.root/pid
        metadata = event.get('image_metadata')
        if metadata is not None:
            metadata = reference_metadata(metadata)
        def materialize(path,kind):
            path=Path(path).resolve()
            if not path.is_relative_to(self.lib.path.parent) or path.suffix.lower() not in ('.png','.jpg','.jpeg','.webp'):
                raise ValueError('项目图像必须来自本地资料目录')
            data = path.read_bytes()
            if metadata is not None and kind == 'generated' and path.suffix.lower() == '.png':
                data = embed_reference_metadata(data, metadata)
            digest=hashlib.sha256(data).hexdigest()
            if digest not in assets:
                relative='assets/'+path.name
                if any(a['file']==relative for a in assets.values()):relative='assets/'+path.stem+'_'+digest[:10]+path.suffix
                target=folder/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
                assets[digest]={'sha256':digest,'file':relative,'name':path.name,'kind':kind,'original_path':str(path)}
            return {'sha256':digest,'name':path.name,'kind':assets[digest]['kind']}
        item=dict(event)
        if metadata is not None:
            item['image_metadata'] = metadata
        if not isinstance(item.get('id'),str):raise ValueError('生成记录需要ID')
        item['inputs']=[materialize(p,'reference') for p in event.get('actual_input_paths',[])]
        item['outputs']=[materialize(p,'generated') for p in event.get('output_paths',[])]
        if event.get('prompt_file'):
            prompt=Path(event['prompt_file']).resolve()
            if prompt.is_relative_to(self.lib.path.parent) and prompt.is_file() and prompt.suffix=='.txt':
                dest=folder/'prompts'/(re.sub(r'[^A-Za-z0-9_-]','_',item['id'])+'.txt');dest.parent.mkdir(exist_ok=True);shutil.copyfile(prompt,dest)
                item['saved_prompt']=str(dest.relative_to(folder))
        events=[e for e in project['events'] if e['id']!=item['id']]+[item]
        project=self.save(dict(project,events=events,assets=list(assets.values())))
        (folder/'generations').mkdir(exist_ok=True)
        (folder/'generations'/(re.sub(r'[^A-Za-z0-9_-]','_',item['id'])+'.json')).write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
        return project

    def image(self,pid,sha):
        project=self.get(pid);asset=next((a for a in project['assets'] if a['sha256']==sha),None)
        if not asset:raise ValueError('项目图像不存在')
        folder=(self.root/pid).resolve();path=(folder/asset['file']).resolve()
        if not path.is_relative_to(folder):raise ValueError('项目图像路径无效')
        return path.read_bytes(),path.suffix

    def temporary_library(self,pid):
        from packs import Packs
        project=self.get(pid);folder=self.root/pid;sid='project-'+pid
        if not project['assets']:raise ValueError('这个项目还没有生成或引用记录')
        archive=folder/'temporary-library.zip';refs=[];profiles=project.get('reference_profiles',{})
        for asset in project['assets']:
            profile=profiles.get(asset['sha256'],{})
            refs.append({'id':'REF-project-'+asset['sha256'][:20],'source_id':sid,
                'title':profile.get('title',asset['name']),'text':profile.get('text',project.get('brief','')),
                'provenance':{'project_id':pid,'asset_kind':asset['kind'],'original_reference_id':profile.get('id')},
                'images':[{'package_path':asset['file'],'sha256':asset['sha256'],'native_to_work':asset['kind']=='reference' and profile.get('native_to_work') is True,
                           'role':'generated-design' if asset['kind']=='generated' else 'reference-art'}]})
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('manifest.json',json.dumps({'format_version':1,'scope':'生成项目临时库，非完整作品库'}))
            z.writestr('references.json',json.dumps(refs,ensure_ascii=False))
            z.writestr('lore2art-catalog.json',json.dumps({'format_version':1,'name':'临时库 · '+project['title'],'tags':['临时库','生成项目',project.get('work','')],'project_id':pid},ensure_ascii=False))
            z.writestr('project.json',json.dumps(project,ensure_ascii=False))
            for asset in project['assets']:z.write(folder/asset['file'],asset['file'])
            for subdir in ('generations','prompts'):
                for path in (folder/subdir).glob('*'):
                    if path.is_file():z.write(path,path.relative_to(folder).as_posix())
        packs=Packs(self.lib);pack=packs.import_zip(archive.read_bytes(),archive.name)
        self.lib.set_source({'id':sid,'name':'临时库 · '+project['title'],'kind':'manual','endpoint':'','enabled':True,
                             'notes':'来自生成项目历史。资料库ID：'+pack['id']+'。生成稿与原作参考分别标注，不能冒充完整原作库。'})
        if self.active():self.set_source(sid,True)
        return pack
