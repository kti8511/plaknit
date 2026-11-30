"""Integration check against every physical stock row in the supplied workbook."""
import json
from pathlib import Path
from openpyxl import load_workbook
from product_catalog import load_catalog

def main():
    root = Path(__file__).resolve().parent
    report = json.loads((root/'stock_unmatched.json').read_text(encoding='utf8'))
    snapshot = json.loads((root/'inventory_snapshot.json').read_text(encoding='utf8'))
    book = load_workbook(report['stock_file'],read_only=True,data_only=True)
    it = book.active.iter_rows(values_only=True)
    headers = list(next(it))
    source = []
    for values in it:
        r = dict(zip(headers,values))
        if r.get('출고상품명') and str(r.get('회사명') or '').strip() != '합계':
            source.append(r)
    book.close()
    assert len(source) == len(snapshot['products']) == report['stock_rows']
    by_code = {p['code']:p for p in snapshot['products']}
    fields = {'총재고':'stock','출고가능':'available','출고지시':'instructed','출고작업중':'processing',
              '입고작업중':'incoming','고객반품':'customer_return','불량':'defective'}
    for r in source:
        p = by_code[str(r['상품코드']).strip()]
        assert p['name'] == str(r['출고상품명'])
        assert p['barcode'] == str(r.get('바코드') or '').strip()
        for key,field in fields.items():
            assert p[field] == int(str(r.get(key) or 0).replace(',','')), (r['상품코드'],key)
    data = json.loads((root/'data.json').read_text(encoding='utf8'))
    view, counts = load_catalog(data,root)
    groups = {r['catalog_key']:r for r in view if r.get('catalog_status') == 'matched'}
    keys = [key for r in groups.values() for key in r['catalog_keys']]
    assert len(keys) == len(set(keys)) == len(source)
    assert sum(r['stock_qty'] for r in groups.values()) == sum(p['stock'] for p in snapshot['products']) == report['physical_stock']
    assert report['sales_facts_unchanged'] or (report.get('sales_metrics_unchanged') and report.get('confirmed_option_corrections'))
    assert report['channel_date_totals_unchanged']
    assert all(x['verified'] for x in report['multiple_option_rows'])
    print('PASS: all WMS names/barcodes/7 quantity columns, unique physical stock coverage, split-option links and sales invariants')
    print(json.dumps(counts,ensure_ascii=False))

if __name__ == '__main__':
    main()
