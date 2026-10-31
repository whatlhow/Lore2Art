"""Resolve MediaWiki file pages and audit reference pixels without upscaling."""
import struct
from urllib.parse import urljoin
from html_tree import Tree


def image_size(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n') and len(data)>=24:
        return struct.unpack('>II',data[16:24])
    if data.startswith((b'GIF87a',b'GIF89a')) and len(data)>=10:
        return struct.unpack('<HH',data[6:10])
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP':
        pos=12
        while pos+8<=len(data):
            kind=data[pos:pos+4];size=int.from_bytes(data[pos+4:pos+8],'little')
            chunk=data[pos+8:pos+8+size]
            if kind==b'VP8X' and len(chunk)>=10:
                return 1+int.from_bytes(chunk[4:7],'little'),1+int.from_bytes(chunk[7:10],'little')
            if kind==b'VP8L' and len(chunk)>=5 and chunk[0]==0x2f:
                bits=int.from_bytes(chunk[1:5],'little')
                return 1+(bits&0x3fff),1+((bits>>14)&0x3fff)
            if kind==b'VP8 ' and len(chunk)>=10 and chunk[3:6]==b'\x9d\x01\x2a':
                return int.from_bytes(chunk[6:8],'little')&0x3fff,int.from_bytes(chunk[8:10],'little')&0x3fff
            pos+=8+size+(size%2)
    if data.startswith(b'\xff\xd8'):
        pos=2
        while pos+4<len(data):
            if data[pos]!=255:pos+=1;continue
            marker=data[pos+1];pos+=2
            if marker in (0xD8,0xD9):continue
            length=int.from_bytes(data[pos:pos+2],'big')
            if marker in (0xC0,0xC1,0xC2,0xC3):
                return int.from_bytes(data[pos+5:pos+7],'big'),int.from_bytes(data[pos+3:pos+5],'big')
            pos+=length
    raise ValueError('Unsupported image header; do not invent pixel dimensions')


def original_file(html,page_url):
    tree=Tree(html)
    for a in tree.root.descendants('a'):
        if a.text.strip() in ('Original file','原始文件','原始檔案'):
            return urljoin(page_url,a.attrs['href'])
    for node in tree.root.descendants():
        if 'fullImageLink' in node.attrs.get('class',''):
            a=next(node.descendants('a'),None)
            if a:return urljoin(page_url,a.attrs['href'])
    raise ValueError('Original-file link not found; inspect file page instead of using its thumbnail')


def eligible(data,minimum=1024,*,exception_reason='',source_original=False,subject_complete=False):
    w,h=image_size(data)
    edge=max(w,h)
    preferred=edge>=minimum
    exception=(800<=edge<minimum and bool(exception_reason.strip()) and source_original and subject_complete)
    tier='preferred' if preferred else 'conditional-approved' if exception else 'needs-review' if edge>=800 else 'below-range'
    return dict(width=w,height=h,long_edge=edge,reference_ready=bool(preferred or exception),quality_tier=tier,
                exception_reason=exception_reason if exception else '')
