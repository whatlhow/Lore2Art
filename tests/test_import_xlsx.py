import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/lore2art/scripts'
sys.path.insert(0, str(SCRIPTS))
from lore import Library
from import_xlsx import import_book


class ImportTests(unittest.TestCase):
    def workbook(self, path, duplicate=False):
        extra = '<row r="7"><c r="B7" t="inlineStr"><is><t>示例角色</t></is></c></row>' if duplicate else ''
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="角色" r:id="r1"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels', '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr('xl/worksheets/sheet1.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheetData><row r="5"><c r="B5" t="inlineStr"><is><t>姓名</t></is></c><c r="D5" t="inlineStr"><is><t>分析</t></is></c></row><row r="6"><c r="B6" t="inlineStr"><is><t>示例角色</t></is></c><c r="D6" t="inlineStr"><is><t>未知，不是官方事实</t></is></c></row>' + extra + '</sheetData><drawing r:id="d1"/></worksheet>')
            z.writestr('xl/worksheets/_rels/sheet1.xml.rels', '<Relationships><Relationship Id="d1" Target="../drawings/drawing1.xml"/></Relationships>')
            z.writestr('xl/drawings/drawing1.xml', '<x:wsDr xmlns:x="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><x:oneCellAnchor><x:from><x:row>5</x:row></x:from><x:pic><a:blip r:embed="im1"/></x:pic></x:oneCellAnchor></x:wsDr>')
            z.writestr('xl/drawings/_rels/drawing1.xml.rels', '<Relationships><Relationship Id="im1" Target="../media/image1.png"/></Relationships>')
            z.writestr('xl/media/image1.png', b'\x89PNG\r\n\x1a\nfixture')

    def test_embedded_image_row_mapping_and_repeat_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / 'test.xlsx'
            self.workbook(book)
            lib = Library(Path(tmp) / 'data/library.sqlite')
            try:
                lib.init()
                first = import_book(lib, book, '角色', '姓名', 'manual')
                self.assertEqual(first['paired_records'], 1)
                second = import_book(lib, book, '角色', '姓名', 'manual')
                self.assertEqual(first['references'], second['references'])
                ref = lib.get('ref', first['references'][0]['ref_id'])
                self.assertEqual(ref['provenance']['row'], 6)
                self.assertEqual(ref['raw_fields']['分析'], '未知，不是官方事实')
                self.assertEqual(ref['tags'], [])
                self.assertFalse(ref['images'][0]['verified'])
                self.assertTrue((lib.path.parent / ref['images'][0]['local_path']).exists())
            finally:
                lib.db.close()

    def test_duplicate_names_fail_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / 'test.xlsx'
            self.workbook(book, duplicate=True)
            lib = Library(Path(tmp) / 'library.sqlite')
            try:
                lib.init()
                with self.assertRaisesRegex(ValueError, 'duplicate'):
                    import_book(lib, book, '角色', '姓名', 'manual')
                self.assertEqual(lib.records('ref'), [])
            finally:
                lib.db.close()

    def test_filename_pairing_after_embedded_images_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / 'test.xlsx'
            self.workbook(book)
            # An explicit empty image relationship leaves filename matching as fallback.
            replacement = Path(tmp) / 'external.xlsx'
            with zipfile.ZipFile(book) as old, zipfile.ZipFile(replacement, 'w') as new:
                for info in old.infolist():
                    data = old.read(info.filename)
                    if info.filename == 'xl/drawings/_rels/drawing1.xml.rels':
                        data = b'<Relationships/>'
                    new.writestr(info.filename, data)
            images = Path(tmp) / 'inputs'
            images.mkdir()
            (images / '示例角色.webp').write_bytes(b'fixture')
            lib = Library(Path(tmp) / 'library.sqlite')
            try:
                lib.init()
                report = import_book(lib, replacement, '角色', '姓名', 'manual', images)
                self.assertEqual(report['paired_records'], 1)
                self.assertEqual(report['missing_images'], [])
            finally:
                lib.db.close()
