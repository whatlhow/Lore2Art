import json,struct,unittest,zlib
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from pack_tags import VERSION,image_properties,normalize

def chunk(kind,data):return len(data).to_bytes(4,'big')+kind+data+zlib.crc32(kind+data).to_bytes(4,'big')
def png(depth=8,color=6,filter_kind=0,transparent=False,interlace=0):
 w,h=4,3;s=depth//8;channels=4 if color==6 else 2;bpp=s*channels
 passes=[(0,0,1,1)] if not interlace else [(0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2)]
 out=bytearray()
 def paeth(a,b,c):
  p=a+b-c;aa=abs(p-a);bb=abs(p-b);cc=abs(p-c)
  return a if aa<=bb and aa<=cc else b if bb<=cc else c
 for x,y,dx,dy in passes:
  xs=list(range(x,w,dx));ys=list(range(y,h,dy))
  if not xs or not ys:continue
  prev=bytes(len(xs)*bpp)
  for yy in ys:
   row=bytearray()
   for xx in xs:
    values=([35,80,130] if channels==4 else [35])+[0 if transparent and xx==2 and yy==2 else 255]
    for value in values:row.extend(bytes([value])*s)
   out.append(filter_kind)
   for i,value in enumerate(row):
    left=row[i-bpp] if i>=bpp else 0;up=prev[i];upper_left=prev[i-bpp] if i>=bpp else 0
    predictor=[0,left,up,(left+up)//2,paeth(left,up,upper_left)][filter_kind]
    out.append((value-predictor)%256)
   prev=row
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,depth,color,0,0,interlace))+chunk(b'IDAT',zlib.compress(out))+chunk(b'IEND',b'')

class PackTagTests(unittest.TestCase):
 def test_png_alpha_with_all_filters_depths_and_interlace(self):
  for depth in (8,16):
   for color in (4,6):
    for filt in range(5):
     for interlace in (0,1):
      for transparent in (False,True):
       with self.subTest(depth=depth,color=color,filter=filt,interlace=interlace,transparent=transparent):
        r=image_properties(png(depth,color,filt,transparent,interlace));self.assertTrue(r['has_alpha_channel']);self.assertEqual(r['transparency'],transparent)
 def test_normalize_deduplicates_semantics_and_discards_counts(self):
  c=dict(version=VERSION,work='明日方舟：终末地',work_type='二游',content_kind='角色库',roster_complete=False,image_properties=dict(formats=['PNG'],alpha_images=0,images=1))
  tags=normalize(['角色','角色库','101条目','终末地','PNG','Alpha','全角色名录'],c)
  self.assertEqual(tags,['明日方舟：终末地','二游','角色库','名录待核','无透明图'])
  self.assertEqual(normalize(tags,c),tags)
