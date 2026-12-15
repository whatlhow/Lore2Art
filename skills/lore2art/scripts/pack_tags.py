"""Evidence-based catalog tags. Counts are statistics, not taxonomy."""
import io
import json
import re
import struct
import zlib

VERSION = 2
FORMATS = {'PNG', 'JPG', 'WebP', 'GIF', 'Alpha', '有透明图', '无透明图', '透明性待核'}
ALIASES = {'角色': '角色库', '人物库': '角色库', '人物资料库': '角色库',
           '角色资料库': '角色库', '角色图文库': '角色库', 'JPEG': 'JPG', 'WEBP': 'WebP', '名录待核验': '名录待核', '名录待验证': '名录待核', '全角色名录待核': '名录待核'}
WORKS = [
    ('万象物语', ('万象物语', 'sdorica'), '二游'),
    ('崩坏：星穹铁道', ('星穹铁道',), '二游'),
    ('明日方舟：终末地', ('终末地',), '二游'),
    ('原神', ('原神',), '二游'),
    ('火焰纹章：回声', ('火焰纹章', 'echoes'), '单机游戏'),
    ('RWBY', ('rwby',), '动画'),
    ('攻壳机动队', ('攻壳',), '动画'),
    ('明日酱的水手服', ('明日酱的水手服',), '漫画'),
]


def decoded_transparency(raw):
    try:
        from PIL import Image, ImageSequence
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(raw)) as image:
            return any(frame.convert('RGBA').getchannel('A').getextrema()[0] < 255
                       for frame in ImageSequence.Iterator(image))
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def image_properties(raw):
    result = dict(format=None, has_alpha_channel=False, transparency=None)
    if raw.startswith(b'\xff\xd8\xff'):
        return dict(result, format='JPG', transparency=False)
    if raw[:6] in (b'GIF87a', b'GIF89a'):
        alpha = bool(re.search(b'\x21\xf9\x04[\x01\x03\x05\x07\x09\x0b\x0d\x0f]', raw))
        return dict(result, format='GIF', has_alpha_channel=alpha, transparency=decoded_transparency(raw) if alpha else False)
    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        alpha = False
        pos = 12
        while pos+8 <= len(raw):
            kind, size = raw[pos:pos+4], int.from_bytes(raw[pos+4:pos+8], 'little')
            data = raw[pos+8:pos+8+size]
            if kind == b'VP8X' and data: alpha |= bool(data[0] & 0x10)
            if kind == b'ALPH': alpha = True
            if kind == b'VP8L' and len(data) >= 5: alpha |= bool(int.from_bytes(data[1:5], 'little') & (1 << 28))
            pos += 8+size+(size & 1)
        return dict(result, format='WebP', has_alpha_channel=alpha, transparency=decoded_transparency(raw) if alpha else False)
    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return result
    result['format'] = 'PNG'
    pos, chunks, transparency = 8, {}, None
    while pos+12 <= len(raw):
        size = int.from_bytes(raw[pos:pos+4], 'big'); kind = raw[pos+4:pos+8]
        if pos+12+size > len(raw): return result
        data = raw[pos+8:pos+8+size]
        if kind in (b'IHDR', b'IDAT', b'tRNS'): chunks.setdefault(kind, []).append(data)
        pos += size+12
    if not chunks.get(b'IHDR'): return result
    width,height,depth,color,_,_,interlace = struct.unpack('>IIBBBBB', chunks[b'IHDR'][0])
    result['has_alpha_channel'] = color in (4,6) or b'tRNS' in chunks
    if not result['has_alpha_channel']: return dict(result, transparency=False)
    if b'tRNS' in chunks:
        return dict(result, transparency=decoded_transparency(raw))
    if depth not in (8,16): return result
    channels = 4 if color == 6 else 2
    sample = depth//8; pixel = channels*sample; alpha_offset = (channels-1)*sample
    passes = [(0,0,1,1)] if not interlace else [(0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2)]
    sizes = [(max(0,(width-x+dx-1)//dx),max(0,(height-y+dy-1)//dy)) for x,y,dx,dy in passes]
    expected = sum(h*(1+w*pixel) for w,h in sizes if w and h)
    if expected > 160*1024*1024: return result
    try:
        decoded = zlib.decompressobj().decompress(b''.join(chunks.get(b'IDAT',[])), expected+1)
    except zlib.error:
        return result
    if len(decoded) != expected: return result
    # Until a nonopaque pixel is found, all previous/left alpha samples are
    # maximal. Compare their expected filtered bytes; RGB need not be decoded.
    pos = 0
    for w,h in sizes:
        if not w or not h: continue
        full = b'\xff'*w; zero = b'\0'*w
        for row in range(h):
            filt = decoded[pos]; data = decoded[pos+1:pos+1+w*pixel];pos += 1+w*pixel
            if filt == 0: expected_alpha = full
            elif filt == 1: expected_alpha = b'\xff'+zero[1:]
            elif filt == 2: expected_alpha = zero if row else full
            elif filt == 3: expected_alpha = b'\x80'+zero[1:] if row else b'\xff'+b'\x80'*(w-1)
            elif filt == 4: expected_alpha = zero if row else b'\xff'+zero[1:]
            else: return result
            for byte in range(sample):
                if data[alpha_offset+byte::pixel] != expected_alpha:
                    return dict(result, transparency=True, alpha_evidence='PNG像素alpha含非全不透明值')
    return dict(result, transparency=False, alpha_evidence='PNG有alpha通道但所有像素均不透明')


def analyze(archive, refs, prefix, name):
    manifest, report = {}, {}
    for item in archive.infolist():
        basename = item.filename.rsplit('/',1)[-1]
        if basename in ('manifest.json','覆盖与缺失报告.json') and item.file_size < 2_000_000:
            try: data=json.loads(archive.read(item))
            except (ValueError,UnicodeError): continue
            if isinstance(data,dict):
                if basename=='manifest.json': manifest=data
                else: report=data
    formats, alpha, channels, unknown, seen = set(),0,0,0,set()
    inspected=[]
    for ref in refs:
        for image in ref.get('images',[]):
            path=image.get('package_path')
            if not path or prefix+path in seen: continue
            seen.add(prefix+path)
            try:
                if archive.getinfo(prefix+path).file_size > 20_000_000: unknown+=1;continue
                properties=image_properties(archive.read(prefix+path))
            except KeyError: unknown+=1;continue
            inspected.append(dict(package_path=path,**properties))
            if properties['format']:formats.add(properties['format'])
            if properties['transparency'] is None:unknown+=1
            channels+=bool(properties['has_alpha_channel']);alpha+=properties['transparency'] is True
    work,kind='',''
    text=(str(manifest.get('work',''))+' '+name).lower()
    for title,aliases,category in WORKS:
        if any(a in text for a in aliases):work,kind=title,category;break
    scope='';complete=False;evidence='缺少来源名录对照，不由条目数或配图率推断完整度'
    coverage=manifest.get('coverage')
    if isinstance(coverage,dict) and coverage:
        values=list(coverage.values())
        complete=all(isinstance(v,dict) and v.get('expected',0)>0 and v['expected']==v.get('discovered') for v in values) and sum(v['expected'] for v in values)==len(refs)
        if complete:scope='＋'.join(coverage);evidence='manifest.coverage逐类expected=discovered且总数与索引相等'
    if str(manifest.get('status','')).startswith('source-roster-complete') and report.get('expected')==report.get('downloaded')==len(refs) and refs:
        complete=True;scope='角色图鉴';evidence='来源频道expected=downloaded=索引条目数'
    period=report.get('scope',{})
    if work=='RWBY' and isinstance(period,dict):
        expected=period.get('core',[])+(period.get('extension_v3',[]) if manifest.get('mode')=='v3' else [])
        actual={r['title'].split(' · ')[0] for r in refs}
        if expected and actual==set(expected):
            complete=True;scope='V3扩展' if manifest.get('mode')=='v3' else '预告＋V1–2';evidence='用户约定时期的具名角色清单与索引逐名一致，非全系列'
    temporary='临时' in name or '非完整库' in name
    if temporary:complete=False;scope='临时选图';evidence='临时样本不作全名录声明'
    return dict(version=VERSION,work=work,work_type=kind,content_kind='临时选图' if temporary else '角色库' if refs else '',
                roster_complete=complete,scope=scope,coverage_evidence=evidence,
                image_properties=dict(formats=sorted(formats),images=len(seen),alpha_images=alpha,channel_images=channels,unknown=unknown,
                    files=inspected,alpha_definition='有透明图表示已检测到非全不透明像素；无法解码时记为待核。'))


def normalize(tags, classification=None):
    c=classification or {}; result=[]
    for tag in tags:
        if not isinstance(tag,str): continue
        tag=ALIASES.get(tag.strip(),tag.strip())
        if not tag or tag in FORMATS or re.fullmatch(r'\d+\s*(条目|条|个角色)',tag): continue
        if c.get('work_type') and tag in ('二游','单机游戏','动画','漫画'):continue
        if c and (tag in FORMATS or tag in ('全角色名录','名录待核') or tag.startswith('范围：')):continue
        for title,aliases,_ in WORKS:
            if c.get('work')==title and tag.lower() in aliases:tag=title;break
        if tag not in result: result.append(tag)
    generated=[c.get('work'),c.get('work_type'),c.get('content_kind')]
    if c.get('roster_complete'):generated+=['全角色名录','范围：'+c['scope']]
    elif c.get('content_kind')=='角色库':generated+=['名录待核']
    if c.get('content_kind')=='临时选图':result=[t for t in result if t!='角色库']
    image=c.get('image_properties',{})
    if image.get('alpha_images',0) and c.get('version') == VERSION:
        generated.append('有透明图')
    elif image.get('images',0):
        generated.append('透明性待核' if image.get('unknown',0) or c.get('version') != VERSION else '无透明图')
    # Work/category are easy to find; user style/artist labels retain their order.
    return list(dict.fromkeys(t for t in generated+result if t))
