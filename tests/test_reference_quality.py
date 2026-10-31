import struct
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from reference_quality import original_file,eligible

class ReferenceQualityTests(unittest.TestCase):
    def test_file_page_uses_original_not_preview(self):
        html='<img src="/thumb/a.png"><a href="https://cdn.example.org/a.png">Original file</a>'
        self.assertEqual(original_file(html,'https://example.org/wiki/File:a.png'),'https://cdn.example.org/a.png')
    def test_low_resolution_cannot_pass(self):
        raw=b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',386,731)
        self.assertFalse(eligible(raw)['reference_ready'])
        raw=b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',1481,2426)
        self.assertTrue(eligible(raw)['reference_ready'])

    def test_original_920px_reference_needs_explicit_quality_exception(self):
        raw=b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',400,920)
        self.assertFalse(eligible(raw)['reference_ready'])
        self.assertEqual(eligible(raw)['quality_tier'],'needs-review')
        self.assertFalse(eligible(raw,exception_reason='原图最高920',source_original=True)['reference_ready'])
        result=eligible(raw,exception_reason='原图最高920，脸和衣装边界清楚',source_original=True,subject_complete=True)
        self.assertTrue(result['reference_ready'])
        self.assertEqual(result['quality_tier'],'conditional-approved')

    def test_webp_dimension_headers(self):
        from reference_quality import image_size
        for kind,chunk in ((b'VP8X',b'\0'*4+(399).to_bytes(3,'little')+(919).to_bytes(3,'little')),
                           (b'VP8L',b'\x2f'+(399+(919<<14)).to_bytes(4,'little')),
                           (b'VP8 ',b'\0'*3+b'\x9d\x01\x2a'+struct.pack('<HH',400,920))):
            payload=b'WEBP'+kind+len(chunk).to_bytes(4,'little')+chunk
            raw=b'RIFF'+len(payload).to_bytes(4,'little')+payload
            self.assertEqual(image_size(raw),(400,920))
