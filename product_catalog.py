"""Resolve sales display identities against the physical inventory catalog."""
import collections
import copy
import json
import re
from pathlib import Path

SIZES = r'4XL|3XL|2XL|XXXL|XXL|XL|XS|FREE|F|S|M|L'
COLORS = {
    'BLACK': 'BLACK', 'BLK': 'BLACK', '블랙': 'BLACK',
    'WHITE': 'WHITE', 'WHT': 'WHITE', '화이트': 'WHITE',
    'NAVY': 'NAVY', 'NVY': 'NAVY', '네이비': 'NAVY',
    'CHARCOAL': 'CHARCOAL', '차콜': 'CHARCOAL',
    'DEEP CHARCOAL': 'DEEPCHARCOAL', '딥차콜': 'DEEPCHARCOAL',
    'VINTAGE CHARCOAL': 'VINTAGECHARCOAL', '빈티지차콜': 'VINTAGECHARCOAL',
    'VINTAGE KHAKI': 'VINTAGEKHAKI', '빈티지카키': 'VINTAGEKHAKI',
    'GREY': 'GREY', 'GRAY': 'GREY', '그레이': 'GREY',
    'LIGHTGREY': 'LIGHTGREY', 'LIGHTGRAY': 'LIGHTGREY', '라이트그레이': 'LIGHTGREY',
    'MELANGE GREY': 'MELANGEGREY', 'M/GREY': 'MELANGEGREY', '멜란지그레이': 'MELANGEGREY',
    'KHAKI': 'KHAKI', '카키': 'KHAKI', 'WASHED KHAKI': 'WASHEDKHAKI', '워시드카키': 'WASHEDKHAKI',
    'BEIGE': 'BEIGE', '베이지': 'BEIGE', 'COBALT': 'COBALT', '코발트': 'COBALT',
    'BLUE': 'BLUE', '블루': 'BLUE', 'BROWN': 'BROWN', '브라운': 'BROWN',
    'LIGHTKHAKI': 'LIGHTKHAKI', '라이트카키': 'LIGHTKHAKI',
    'DARKGREY': 'DARKGREY', '다크그레이': 'DARKGREY',
}

def norm(value):
    text = str(value or '').upper().replace('`', "'").replace('세비오버핏', '세미오버핏')
    return re.sub(r'[\s_\-()/\[\],]', '', text)

def size(value):
    found = re.findall(r'(?:^|[^A-Z0-9])(' + SIZES + r')(?=$|[^A-Z0-9])', str(value or '').upper())
    found = set({'XXL': '2XL', 'XXXL': '3XL', 'F': 'FREE'}.get(x, x) for x in found)
    return next(iter(found)) if len(found) == 1 else ''

def parse(name, color='', option=''):
    text = re.sub(r'^\[(?:\d+차 리오더|헤비쮸리)\]\s*', '', str(name or ''))
    text = text.replace('(싱글렛)', '').replace(' (싱글렛)', '')
    sz = size(option)
    suffix = re.search(r'(?:[_\s])(' + SIZES + r')$', text, re.I)
    if suffix:
        if not sz:
            sz = size(suffix[1])
        text = text[:suffix.start()].strip()
    col = COLORS.get(str(color or '').upper(), norm(color))
    if not col:
        option_text = str(option or '').upper()
        for alias in sorted(COLORS, key=len, reverse=True):
            if re.search(r'(?:^|[\s:/])' + re.escape(alias) + r'(?=$|[\s:/])', option_text):
                col = COLORS[alias]
                break
    # Only remove a complete color suffix. Do not conflate light, melange or vintage colors.
    for alias in sorted(COLORS, key=len, reverse=True):
        match = re.search(r'(?:^|[_\s(])' + re.escape(alias) + r'\)?$', text, re.I)
        if match:
            extracted = COLORS[alias]
            if not col:
                col = extracted
            if col == extracted:
                text = text[:match.start()].strip()
            break
    return norm(text), col, sz

def canonicalize(rows, snapshot, rules):
    products = snapshot.get('products', [])
    by_name = collections.defaultdict(list)
    by_barcode = collections.defaultdict(list)
    by_option = collections.defaultdict(list)
    for p in products:
        by_name[norm(p['name'])].append(p)
        if p.get('barcode'):
            by_barcode[norm(p['barcode'])].append(p)
        by_option[parse(p['name'])].append(p)
    explicit = collections.defaultdict(list)
    for r in rules:
        explicit[(norm(r['name']), norm(r.get('color')), size(r.get('size')))].extend(by_name[norm(r['stock_name'])])
    output = []
    report = collections.Counter()
    for original in rows:
        r = copy.deepcopy(original)
        if r.get('source_type') == '정산조정' or r.get('match_status') == '비상품':
            r['catalog_status'] = 'adjustment'
            output.append(r)
            continue
        opts = r.get('option_quantities')
        if isinstance(opts, list) and len(opts) > 1:
            report['multiple_options'] += 1
            r['catalog_status'] = 'multiple_options'
            # Never attach a multi-option aggregate to the last option's inventory.
            r['stock_qty'] = 0
            output.append(r)
            continue
        color, option = r.get('color', ''), r.get('size', '')
        if isinstance(opts, list) and len(opts) == 1:
            color, option = opts[0].get('color', ''), opts[0].get('size', '')
        identity = parse(r['name'], color, option)
        candidates = explicit.get((norm(r['name']), norm(color), size(option)), [])
        candidates = [p for p in candidates if not identity[2] or parse(p['name'])[2] == identity[2]]
        method = 'approved_alias'
        if not candidates:
            candidates = by_option.get(identity, []) if identity[2] else []
            method = 'name_option'
        if not candidates and identity[2] and not identity[1]:
            colors = {key[1] for key in by_option if key[0] == identity[0]}
            candidates = [p for key, ps in by_option.items() if len(colors) == 1 and key[0] == identity[0] and key[2] == identity[2] for p in ps]
            method = 'unique_color_option'
        if not candidates and identity[2]:
            style = str(r.get('style_no') or r.get('source_product_code') or '').upper()
            if re.fullmatch(r'P[A-Z][0-9A-Z]{6}', style):
                candidates = [p for p in products if str(p.get('barcode', '')).upper().startswith(style)
                              and parse(p['name'])[1:] == identity[1:]]
                method = 'source_style_option'
        if not candidates and identity[2]:
            candidates = by_barcode.get(norm(r.get('stock_barcode') or r.get('match_sku')), [])
            candidates = [p for p in candidates if parse(p['name']) == identity]
            method = 'barcode_option'
        unique = {p['key']: p for p in candidates}
        if len(unique) != 1:
            r['catalog_status'] = 'unresolved'
            r['stock_qty'] = 0
            report['unresolved'] += 1
        else:
            p = next(iter(unique.values()))
            sz = parse(p['name'])[2]
            base = re.sub(r'(?:[_\s])(' + SIZES + r')$', '', p['name'], flags=re.I)
            r.update(catalog_status='matched', catalog_key=p['key'], catalog_name=p['name'],
                     catalog_product=base, catalog_size=sz, catalog_method=method,
                     stock_name=p['name'], stock_barcode=p.get('barcode', ''),
                     stock_qty=p['stock'], stock_match_exact=True)
            report['matched'] += 1
        output.append(r)
    assert len(output) == len(rows)
    for a, b in zip(rows, output):
        for key in ['qty', 'payment', 'gross', 'orders', 'daily', 'name', 'color', 'size']:
            assert a.get(key) == b.get(key)
    return output, dict(report)

def load_catalog(rows, root=Path('.')):
    path = root / 'inventory_snapshot.json'
    if not path.exists():
        return rows, {}
    snapshot = json.loads(path.read_text(encoding='utf-8-sig'))
    rules_path = root / 'stock_option_matches.json'
    rules = json.loads(rules_path.read_text(encoding='utf-8-sig')) if rules_path.exists() else []
    return canonicalize(rows, snapshot, rules)
