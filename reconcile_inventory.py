"""Refresh physical stock and verified sales links without changing sales facts."""
import argparse
import collections
import copy
import hashlib
import json
from pathlib import Path
from export_inventory_snapshot import export_snapshot
from product_catalog import canonicalize, load_catalog

ROOT = Path(__file__).resolve().parent

def sales_facts(rows):
    stock_fields = {'stock_qty','stock_barcode','stock_name','stock_match_exact','match_sku','previous_match_sku'}
    return [{k:v for k,v in r.items() if k not in stock_fields and not k.startswith('catalog_')} for r in rows]

def update_inventory(source):
    source = Path(source).resolve()
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    data_before = (ROOT/'data.json').read_bytes()
    original = json.loads(data_before.decode('utf-8-sig'))
    before_facts = sales_facts(original)
    snapshot = export_snapshot(source,write=False)
    rules = json.loads((ROOT/'stock_option_matches.json').read_text(encoding='utf8'))
    linked, counts = canonicalize(original, snapshot, rules)
    output = []
    unresolved = []
    split_verified = []
    changed_keys = 0
    for index, (old, linked_row) in enumerate(zip(original, linked)):
        r = copy.deepcopy(old)
        for k in list(r):
            if k.startswith('catalog_') and k not in ('catalog_component_plan','catalog_verified_identity','catalog_requires_source_options'):
                del r[k]
        if linked_row.get('catalog_status') == 'matched':
            r.update({k:v for k,v in linked_row.items() if k.startswith('catalog_') or k in ('stock_qty','stock_barcode','stock_name','stock_match_exact')})
            if r.get('match_sku') != r['stock_barcode']:
                if r.get('match_sku'):
                    r.setdefault('previous_match_sku', r['match_sku'])
                    changed_keys += 1
                r['match_sku'] = r['stock_barcode']
        elif linked_row.get('catalog_status') == 'multiple_options':
            components = []
            for option in old['option_quantities']:
                x = dict(old, color=option.get('color',''),size=option.get('size',''),option_quantities=[option])
                mapped, _ = canonicalize([x], snapshot, rules)
                c = mapped[0]
                components.append(dict(color=option.get('color',''), size=option.get('size',''), qty=option['qty'],
                                       status=c.get('catalog_status'),key=c.get('catalog_key'),name=c.get('catalog_name')))
            verified = all(c['status'] == 'matched' for c in components)
            r.update(stock_qty=0,stock_name='',stock_barcode='',stock_match_exact=False,
                     catalog_status='multiple_options_verified' if verified else 'multiple_options',
                     catalog_option_matches=components)
            split_verified.append(dict(source_index=index,retailer=old['retailer'],name=old['name'],verified=verified,options=components))
        else:
            r.update(stock_qty=0,stock_name='',stock_barcode='',stock_match_exact=False,
                     catalog_status=linked_row.get('catalog_status'))
            if linked_row.get('catalog_status') == 'unresolved':
                r['catalog_reason'] = linked_row['catalog_reason']
                unresolved.append(dict(source_index=index, retailer=old.get('retailer'),name=old['name'],
                                       color=old.get('color',''),size=old.get('size',''),
                                       standard_name=old.get('standard_name',''),reason=r['catalog_reason']))
        output.append(r)
    assert sales_facts(output) == before_facts, 'Sales source facts changed'
    view, view_report = load_catalog(output,ROOT,snapshot=snapshot)
    groups = {r['catalog_key']:r for r in view if r.get('catalog_status') == 'matched'}
    keys = [k for r in groups.values() for k in r['catalog_keys']]
    assert len(keys) == len(set(keys)) == len(snapshot['products']), 'Physical stock duplicated or missing'
    total_stock = sum(p['stock'] for p in snapshot['products'])
    assert sum(r['stock_qty'] for r in groups.values()) == total_stock
    controls = collections.defaultdict(lambda: collections.defaultdict(float))
    for label, rr in [('source',original),('view',view)]:
        for r in rr:
            for d in r.get('daily',[]):
                for k in ['qty','payment','gross','orders']:
                    controls[label][(r.get('retailer'),d['date'],k)] += float(d.get(k,0) or 0)
    assert controls['source'] == controls['view'], 'Channel/date sales totals changed'
    report = dict(stock_file=str(source), stock_column='총재고', captured_at=snapshot['captured_at'],
                  source_sha256=source_hash,
                  data_rows=len(original),stock_rows=len(snapshot['products']),
                  matched_data_rows=counts['matched'],unmatched_data_rows=unresolved,
                  unmatched_stock_rows=[],multiple_option_rows=split_verified,
                  inventory_without_sales_rows=view_report['inventory_only_rows'],
                  physical_stock=total_stock,physical_stock_groups=len(groups),
                  corrected_legacy_sku_rows=changed_keys,
                  unresolved_reasons=dict(collections.Counter(r['reason'] for r in unresolved)),
                  sales_facts_sha256=hashlib.sha256(json.dumps(before_facts,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
                  sales_facts_unchanged=True,channel_date_totals_unchanged=True)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash, 'WMS source changed during import'
    assert (ROOT/'data.json').read_bytes() == data_before, 'Sales file changed during import'
    for filename,payload in [('data.json',output),('inventory_snapshot.json',snapshot),('stock_unmatched.json',report)]:
        (ROOT/filename).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('unmatched_data_rows','unmatched_stock_rows','multiple_option_rows')},ensure_ascii=False,indent=2))
    return report

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    update_inventory(parser.parse_args().source)
