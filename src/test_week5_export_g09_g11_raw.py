from __future__ import annotations
import csv
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
import week5_export_g09_g11_raw as m


class Week5LocalExportTests(unittest.TestCase):
    def test_01_frozen_ids(self):
        self.assertEqual(set(m.TARGETS),{'G09','G11'})

    def test_02_paths_no_root_changes(self):
        self.assertEqual(m.DEST.relative_to(m.ROOT).parts[:2],('outputs','week5'))

    def test_03_selection_and_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/'raw.jsonl';chunks=root/'chunks.jsonl';reject=root/'rej.csv'
            rr=[];cc=[]
            for report,report_id in m.TARGETS.items():
                for i in range(1,6):
                    cid=report_id+f'::chunk-{i:05d}'
                    text='TEST '+report+' '+str(i)
                    cc.append({'report_id':report_id,'chunk_id':cid,'text':text})
                    rr.append({'report_id':report_id,'chunk_id':cid,'chunk_sha256':hashlib.sha256(text.encode()).hexdigest(),'parsed':{}})
            rr.append({'report_id':'OTHER','chunk_id':'bad','chunk_sha256':'none'})
            raw.write_text(''.join(json.dumps(x)+'\n' for x in rr),encoding='utf-8')
            chunks.write_text(''.join(json.dumps(x)+'\n' for x in cc),encoding='utf-8')
            with reject.open('w',newline='',encoding='utf-8') as f:
                w=csv.DictWriter(f,fieldnames=['report_id','chunk_id','reason']);w.writeheader();w.writerow({'report_id':m.TARGETS['G09'],'chunk_id':'a','reason':'test'});w.writerow({'report_id':'OTHER','chunk_id':'b','reason':'private'})
            output,receipt=m.payloads({'raw_extractions.jsonl':raw,'source_chunks.jsonl':chunks},{'original_extraction_rejections.csv':reject})
            self.assertEqual(len(output),4)
            self.assertEqual(len(output['raw_extractions.jsonl'].splitlines()),10)
            self.assertEqual(len(output['source_chunks.jsonl'].splitlines()),10)
            self.assertNotIn(b'private',output['original_extraction_rejections.csv'])
            dest=root/'export.zip'
            m.write_zip_atomic(dest,output)
            m.write_zip_atomic(dest,output)
            with zipfile.ZipFile(dest) as z:
                self.assertEqual(len(z.namelist()),4)
                self.assertIn('week5_raw_g09_g11/receipt.json',z.namelist())

    def test_04_absence_fails_closed(self):
        with self.assertRaises(RuntimeError):
            m.payloads({'raw_extractions.jsonl':Path('/NONEXISTENT'), 'source_chunks.jsonl':Path('/NONEXISTENT')},{})

    def test_05_no_azure_import(self):
        body=Path(m.__file__).read_text(encoding='utf-8')
        self.assertNotIn('from openai import',body)
        self.assertNotIn('neo4j import',body)


if __name__=='__main__':
    unittest.main(verbosity=2)
