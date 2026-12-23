"""Resolve sales display identities against the physical inventory catalog."""
import collections
import copy
import json
import re
from functools import lru_cache
from pathlib import Path

SIZES = r'5XL|4XL|3XL|2XL|XXXXL|XXXL|XXL|XL|XS|FREE|F|S|M|L'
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
COLORS.update({
    'MINT BLUE':'MINTBLUE','민트블루':'MINTBLUE',
    'RED':'RED','레드':'RED','MINT':'MINT','민트':'MINT','ORANGE':'ORANGE','오렌지':'ORANGE',
    'GREEN':'GREEN','그린':'GREEN','DARK GREEN':'DARKGREEN','다크그린':'DARKGREEN',
    'DARK BROWN':'DARKBROWN','다크브라운':'DARKBROWN','LIGHT BLUE':'LIGHTBLUE','라이트블루':'LIGHTBLUE',
    'BLUE GREY':'BLUEGREY','블루그레이':'BLUEGREY','ASH BLUE':'ASHBLUE','애쉬블루':'ASHBLUE',
    'PINK':'PINK','핑크':'PINK','SAGE':'SAGE','세이지':'SAGE','LIME':'LIME','라임':'LIME',
    'YELLOW':'YELLOW','옐로우':'YELLOW','YELLOW GREEN':'YELLOWGREEN','옐로우그린':'YELLOWGREEN',
    'NEON YELLOW':'NEONYELLOW','네온옐로우':'NEONYELLOW','OLIVE':'OLIVE','올리브':'OLIVE',
    'LAVENDER':'LAVENDER','라벤더':'LAVENDER','CREAM':'CREAM','크림':'CREAM',
    'IVORY':'IVORY','아이보리':'IVORY','BRICK':'BRICK','브릭':'BRICK',
    'WASHED BLACK':'WASHEDBLACK','워시드블랙':'WASHEDBLACK',
    'KHAKI GREY':'KHAKIGREY','카키그레이':'KHAKIGREY','WARM GREY':'WARMGREY','웜그레이':'WARMGREY',
    'W/GREY':'BACKMELANGEGREY','백멜란지그레이':'BACKMELANGEGREY',
    'L/GREY':'LIGHTGREY','L/KHAKI':'LIGHTKHAKI','챠콜':'CHARCOAL',
    'LIGHT GREY':'LIGHTGREY','LIGHT GRAY':'LIGHTGREY','LIGHT KHAKI':'LIGHTKHAKI',
    'DARK GREY':'DARKGREY','MELANGEGRAY':'MELANGEGREY',
})

def norm(value):
    text = str(value or '').upper().replace('`', "'").replace('세비오버핏', '세미오버핏')
    text = re.sub(r"RUNNER['’]?S", "RUNNER'S", text)
    text = text.replace('7인치', '7"')
    if text.startswith('KINTERRA'):
        text = text.replace('스포츠', '')
        if '베이직' in text and '릴렉스' in text and '롱슬리브' in text:
            text = re.sub(r'퀵\s*드라이', '', text)
    text = text.replace('(이너내장)', '').replace('(롱 슬리브)', '').replace('(롱슬리브)', '').replace('(베이직)', '').replace('(가제)', '')
    aliases = {
        'ICELITE SEMI OVERFIT SHIRT JACKET':'ICE LITE 세미오버핏 셔켓',
        'QUICKDRY VENTILATION RUNNING TOP':'퀵드라이 벤틸레이션 러닝탑',
    }
    for before, after in aliases.items():
        text = text.replace(before, after)
    return re.sub(r'[\s_\-()/\[\],]', '', text)

def size(value):
    found = re.findall(r'(?:^|[^A-Z0-9])(' + SIZES + r')(?=$|[^A-Z0-9])', str(value or '').upper())
    found = set({'XXL': '2XL', 'XXXL': '3XL', 'XXXXL':'4XL', 'F': 'FREE'}.get(x, x) for x in found)
    return next(iter(found)) if len(found) == 1 else ''

def size_tokens(value):
    tokens = re.findall(r'(?:^|[^A-Z0-9])(' + SIZES + r')(?=$|[^A-Z0-9])', str(value or '').upper())
    return {size(t) for t in tokens}

@lru_cache(maxsize=32768)
def parse(name, color='', option=''):
    # Older retailer imports sometimes put a bare size in the color column.
    if not size_tokens(option) and re.fullmatch(SIZES, str(color or '').strip(), re.I):
        option, color = color, option
    text = re.sub(r'^\[(?:\d+차 리오더|헤비[쮸쭈]리|\d+/\d+[^\]]*(?:발송|출고))\]\s*', '', str(name or ''))
    text = text.replace('(싱글렛)', '').replace(' (싱글렛)', '')
    text = re.sub(r'\s+단품$', '', text)
    if len(size_tokens(option)) > 1:
        return norm(text), '', 'MULTIPLE'
    sz = size(option)
    suffix = re.search(r'(?:[_\s-])(' + SIZES + r')$', text, re.I)
    if suffix:
        if not sz:
            sz = size(suffix[1])
        text = text[:suffix.start()].strip()
    color_map = {norm(k):v for k,v in COLORS.items()}
    col = color_map.get(norm(color), norm(color))
    if not col:
        option_text = str(option or '').upper()
        found_colors = []
        for alias in sorted(COLORS, key=len, reverse=True):
            pattern = r'(?<![A-Z가-힣])' + r'\s*'.join(re.escape(c) for c in re.sub(r'\s+', '', alias)) + r'(?![A-Z가-힣])'
            for m in re.finditer(pattern, option_text):
                if not any(m.start() < end and start < m.end() for start,end,_ in found_colors):
                    found_colors.append((m.start(),m.end(),COLORS[alias]))
        colors = {c for _,_,c in found_colors}
        col = next(iter(colors)) if len(colors) == 1 else norm(option_text) if colors else ''
    # Match the whole normalized suffix, longest first: LIGHT GREY must not become GREY.
    for _ in range(2):
        suffixes = []
        for m in re.finditer(r'[_\s(-]', text):
            extracted = color_map.get(norm(text[m.end():].rstrip(')')))
            if extracted and (not col or col == extracted):
                suffixes.append((m.start(), extracted))
        if not suffixes:
            # Korean source names may join the product and color without a separator.
            for alias in sorted(COLORS,key=lambda a:len(norm(a)),reverse=True):
                if not re.search('[가-힣]',alias):
                    continue
                if text.endswith(alias) and len(text) > len(alias) + 6 and (not col or col == COLORS[alias]):
                    suffixes.append((len(text)-len(alias),COLORS[alias]))
                    break
        if not suffixes:
            break
        pos, extracted = min(suffixes)
        col = col or extracted
        text = text[:pos].strip()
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
        parsed = parse(p['name'])
        by_option[parsed].append(p)
        if not parsed[1] and re.fullmatch(r'P[A-Z0-9]{7}BLK[A-Z0-9]+',str(p.get('barcode','')).upper()):
            by_option[(parsed[0],'BLACK',parsed[2])].append(p)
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
        verified = r.get('catalog_verified_identity')
        if verified and verified.get('evidence'):
            identity = parse(verified['name'],verified['color'],verified['size'])
        standard = parse(r.get('standard_name', ''))
        # Older imports kept the original options in standard_name, not separate fields.
        # Use those options only if the product itself agrees and explicit options do not conflict.
        if not r.get('catalog_requires_source_options') and standard[0] == identity[0] and standard[2] and (not identity[2] or standard[2] == identity[2]) and (not identity[1] or standard[1] == identity[1]):
            identity = (identity[0], identity[1] or standard[1], identity[2] or standard[2])
        candidates = explicit.get((norm(r['name']), norm(color), size(option)), [])
        # An approved one-size item may be sold as FREE while the stock name omits its size.
        candidates = [p for p in candidates if not identity[2] or (parse(p['name'])[2] or 'FREE') == identity[2]]
        method = 'approved_alias'
        if not candidates:
            candidates = by_option.get(identity, []) if identity[2] else []
            method = 'name_option'
        if not candidates and not identity[2]:
            # No size is inferred for garments. A catalog's explicitly size-free item can match as-is.
            candidates = [p for key, ps in by_option.items() if key[:2] == identity[:2] and key[2] in ('', 'FREE') for p in ps]
            method = 'size_free_catalog'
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
        physical = list(unique.values())
        # Identical WMS names in separate stock codes represent the same sellable option.
        if len(unique) > 1 and len({norm(p['name']) for p in physical}) == 1:
            p = dict(physical[0])
            p['keys'] = sorted(unique)
            p['key'] = 'name:' + norm(p['name'])
            p['stock'] = sum(x['stock'] for x in physical)
            unique = {p['key']: p}
        if len(unique) != 1:
            for field in ('catalog_key','catalog_keys','catalog_name','catalog_product','catalog_size','catalog_method'):
                r.pop(field,None)
            r['catalog_status'] = 'unresolved'
            r['catalog_identity'] = dict(product=identity[0], color=identity[1], size=identity[2])
            r['catalog_reason'] = ('복수 사이즈 원본 확인 필요' if identity[2] == 'MULTIPLE' else
                                   '재고 원본 중복 정의' if unique else
                                   '세트·팩 구성 확인' if re.search(r'\[(?:SET|\d+PACK|1\+1)\]', r['name'], re.I) or 'PACK' in r['name'] else
                                   '원본 사이즈 미기재' if not identity[2] else
                                   '원본 색상 미기재' if not identity[1] else '재고 원본 대응 품목 없음')
            r['stock_qty'] = 0
            report['unresolved'] += 1
        else:
            p = next(iter(unique.values()))
            r.pop('catalog_reason',None)
            r.pop('catalog_identity',None)
            sz = parse(p['name'])[2]
            base = re.sub(r'(?:[_\s-])(' + SIZES + r')$', '', p['name'], flags=re.I)
            r.update(catalog_status='matched', catalog_key=p['key'], catalog_name=p['name'],
                     catalog_keys=p.get('keys', [p['key']]),
                     catalog_product=base, catalog_size=sz, catalog_method=method,
                     stock_name=p['name'], stock_barcode=p.get('barcode', ''),
                     match_sku=p.get('barcode', ''),
                     stock_qty=p['stock'], stock_match_exact=True)
            report['matched'] += 1
        output.append(r)
    # A channel's unchanged product ID can bridge a renamed listing, but never a reused ID.
    product_ids = collections.defaultdict(set)
    def ids(r):
        channel = str(r.get('retailer', '')).upper()
        return [(channel,k,str(r[k]).strip()) for k in ('mall_no','style_no','source_product_code')
                if r.get(k) and str(r[k]).strip().lower() not in ('nan','none','0','-')]
    for r in output:
        if r.get('catalog_status') == 'matched':
            for ident in ids(r):
                product_ids[ident].add(parse(r['catalog_name'])[0])
    for r in output:
        if r.get('catalog_status') != 'unresolved':
            continue
        if r.get('catalog_requires_source_options') and not r.get('catalog_verified_identity'):
            continue
        roots = set().union(*(product_ids[k] for k in ids(r) if len(product_ids[k]) == 1))
        if len(roots) != 1:
            continue
        root = next(iter(roots))
        _, col, sz = parse(r['name'],r.get('color',''),r.get('size',''))
        std = parse(r.get('standard_name',''))
        if std[0] == root and (not sz or std[2] == sz) and (not col or std[1] == col):
            col, sz = col or std[1], sz or std[2]
        if not sz:
            continue
        candidates = by_option.get((root,col,sz),[])
        if len(candidates) != 1:
            continue
        p = candidates[0]
        r.update(catalog_status='matched',catalog_key=p['key'],catalog_keys=[p['key']],catalog_name=p['name'],
                 catalog_product=re.sub(r'(?:[_\s-])(' + SIZES + r')$', '', p['name'], flags=re.I),
                 catalog_size=sz,catalog_method='verified_channel_product_id',stock_name=p['name'],
                 stock_barcode=p.get('barcode',''),match_sku=p.get('barcode',''),stock_qty=p['stock'],stock_match_exact=True)
        r.pop('catalog_reason',None)
        report['unresolved'] -= 1
        report['matched'] += 1
    assert len(output) == len(rows)
    for a, b in zip(rows, output):
        for key in ['qty', 'payment', 'gross', 'orders', 'daily', 'name', 'color', 'size']:
            assert a.get(key) == b.get(key)
    return output, dict(report)

def option_list(options):
    """Older imports stored {'블랙 : XL': 4}; use the same list form as newer rows."""
    result = []
    for label, qty in options.items():
        parts = [part.strip() for part in label.split(' : ')]
        result.append(dict(color=' '.join(p for p in parts if not size(p)),
                           size=next((p for p in parts if size(p)), ''), qty=qty))
    return result

def load_catalog(rows, root=Path('.'), *, snapshot=None):
    path = root / 'inventory_snapshot.json'
    if snapshot is None and not path.exists():
        return rows, {}
    if snapshot is None:
        snapshot = json.loads(path.read_text(encoding='utf-8-sig'))
    rules_path = root / 'stock_option_matches.json'
    rules = json.loads(rules_path.read_text(encoding='utf-8-sig')) if rules_path.exists() else []
    prepared = []
    split = 0
    for original in rows:
        if isinstance(original.get('option_quantities'), dict):
            original = dict(original, option_quantities=option_list(original['option_quantities']))
        opts = original.get('option_quantities')
        daily = original.get('daily', [])
        if not (isinstance(opts, list) and len(opts) > 1 and len(daily) == 1
                and sum(float(o.get('qty', 0)) for o in opts) == float(original.get('qty', 0))
                and float(daily[0].get('qty', 0)) == float(original.get('qty', 0))):
            prepared.append(original)
            continue
        split += 1
        parent = copy.deepcopy(original)
        parent.update(name=original['name'] + ' 옵션 합산 결제액 (옵션별 배분 제외)',
                      source_type='정산조정', match_status='비상품', qty=0,
                      original_source_name=original['name'], option_quantities=[])
        parent['daily'][0]['qty'] = 0
        prepared.append(parent)
        for o in opts:
            r = copy.deepcopy(original)
            r.update(qty=o['qty'], color=o.get('color', ''), size=o.get('size', ''),
                     payment=0, gross=0, orders=0, option_quantities=[o],
                     payment_verified=False, catalog_quantity_component=True)
            r['daily'] = [dict(date=daily[0]['date'], qty=o['qty'], payment=0, gross=0, orders=0)]
            prepared.append(r)
    def totals(rr):
        result = collections.defaultdict(float)
        for r in rr:
            for d in r.get('daily', []):
                for k in ('qty','payment','gross','orders'):
                    result[(r.get('retailer'),d['date'],k)] += float(d.get(k, 0) or 0)
        return dict(result)
    assert totals(rows) == totals(prepared), 'Option expansion changed channel/day totals'
    result, report = canonicalize(prepared, snapshot, rules)
    represented = {k for r in result if r.get('catalog_status') == 'matched' for k in r['catalog_keys']}
    stock_only = []
    for p in snapshot['products']:
        if p['key'] not in represented:
            stock_only.append(dict(name=p['name'], color='', size='', retailer='재고전용',
                                   source_type='재고', qty=0, payment=0, gross=0, orders=0,
                                   received_qty=0, stock_qty=p['stock'], stock_barcode=p['barcode'],
                                   match_sku=p['barcode'], standard_name=p['name'], daily=[],
                                   catalog_status='matched', catalog_key=p['key'], catalog_keys=[p['key']],
                                   catalog_name=p['name'], catalog_product=re.sub(r'(?:[_\s-])(' + SIZES + r')$', '', p['name'], flags=re.I),
                                   catalog_size=parse(p['name'])[2], stock_match_exact=True,
                                   stock_name=p['name'], catalog_inventory_only=True))
    # Stock-only entries use the same grouping identity as duplicate WMS names already in sales.
    stock_names = collections.defaultdict(list)
    for p in snapshot['products']:
        stock_names[norm(p['name'])].append(p)
    for r in stock_only:
        peers = stock_names[norm(r['name'])]
        if len(peers) > 1:
            r.update(catalog_key='name:' + norm(r['name']), catalog_keys=sorted(p['key'] for p in peers),
                     stock_qty=sum(p['stock'] for p in peers))
    result.extend(stock_only)
    report['option_source_rows'] = split
    report['source_rows'] = len(rows)
    report['inventory_only_rows'] = len(stock_only)
    return result, report


def color_sequence(text):
    found = []
    value = str(text or '').upper()
    for alias in sorted(COLORS, key=lambda a: len(norm(a)), reverse=True):
        pattern = r'(?<![A-Z가-힣])' + re.escape(alias).replace(r'\ ', r'\s*') + r'(?![A-Z가-힣])'
        for m in re.finditer(pattern, value):
            if not any(m.start() < b and a < m.end() for a,b,_ in found):
                found.append((m.start(),m.end(),COLORS[alias]))
    return [c for _,_,c in sorted(found)]


def bundle_options(row):
    """Only expand explicit component options; already decomposed source units stay intact."""
    if row.get('source_type') in ('팩분해','세트분해','정산조정') or row.get('catalog_quantity_component'):
        return None
    name = re.sub(r'^(?:\[[^\]]*(?:리오더|헤비[쭈쮸]리)[^\]]*\]\s*)+', '', row['name'])
    pack = re.match(r'^\[(2PACK|1\+1)\]\s*(.+)$', name, re.I)
    if pack:
        colors = color_sequence(row.get('color',''))
        sizes = [size(s) for s in re.findall(r'(?:^|[^A-Z0-9])(' + SIZES + r')(?=$|[^A-Z0-9])',str(row.get('size','')).upper())]
        # One repeated size is explicit for a common-size pack; two colors must be present.
        if len(colors) == 2 and len(sizes) in (1,2):
            sizes = sizes * 2 if len(sizes) == 1 else sizes
            return [dict(name=pack[2],color=c,size=s,factor=1) for c,s in zip(colors,sizes)]
    if name.upper().startswith('[SET]'):
        names = [x.strip() for x in name[5:].split('+')]
        if len(names) != 2:
            return None
        if names[0].startswith('TECH SWEAT') and names[1].startswith('피그먼트'):
            names[1] = 'TECH SWEAT ' + names[1]
        if names[0].startswith('ESSENTIAL HEAT') and names[1] == '팬츠':
            names[1] = 'ESSENTIAL HEAT 기모 러닝팬츠'
        parts = str(row.get('color','')) + ' / ' + str(row.get('size',''))
        colors = color_sequence(row.get('color','') or row.get('size',''))
        # Shared set color is safe only when both components independently match the WMS catalog.
        if len(colors) == 1:
            colors *= 2
        sizes = [size(s) for s in re.findall(r'(?:^|[^A-Z0-9])(' + SIZES + r')(?=$|[^A-Z0-9])',parts.upper())]
        if len(colors) == 2 and len(sizes) == 2:
            return [dict(name=n,color=c,size=s,factor=1) for n,c,s in zip(names,colors,sizes)]
    return None


def inventory_sales_view(rows, snapshot, rules):
    """Separate original order/pack counts from single-SKU inventory consumption units."""
    output, audit = [], []
    for index, original in enumerate(rows):
        if original.get('catalog_inventory_only') or original.get('source_type') == '정산조정':
            output.append(original)
            continue
        plans = original.get('catalog_component_plan', [])
        automatic = bundle_options(original)
        # Counts written next to each option are exact quantities, not pack multipliers.
        if not plans and not automatic and len(original.get('daily',[])) == 1 and not original.get('catalog_quantity_component'):
            segments = str(original.get('size','')).split('/')
            parts = []
            for segment in segments:
                m = re.fullmatch(r'\s*(.*?)\s+(\d+)개\s*',segment)
                if not m:
                    break
                colors = color_sequence(m[1])
                col = colors[0] if len(colors) == 1 else original.get('color','')
                sz = size(m[1])
                if not sz or not col:
                    break
                parts.append(dict(name=original['name'],color=col,size=sz,qty=int(m[2])))
            else:
                if len(parts)>1 and sum(c['qty'] for c in parts) == float(original.get('qty',0)):
                    plans = [dict(date=original['daily'][0]['date'],components=parts)]
        if not plans and automatic:
            plans = [dict(date=d['date'],components=[dict(c,qty=float(d.get('qty',0))*c['factor']) for c in automatic])
                     for d in original.get('daily',[]) if d.get('qty')]
        parent = copy.deepcopy(original)
        children = []
        resolved = set()
        for plan in plans:
            date = plan['date']
            days = [d for d in original.get('daily',[]) if d['date'] == date]
            if len(days) != 1 or date in resolved:
                continue
            mapped = []
            for component in plan['components']:
                child = dict(original, name=component['name'],color=component['color'],size=component['size'],
                             standard_name='',option_quantities=[],source_type='구성품',
                             qty=component['qty'],payment=0,gross=0,orders=0,
                             catalog_quantity_component=True,catalog_bundle_component=True,
                             catalog_parent_name=original['name'],payment_verified=False,
                             daily=[dict(date=date,qty=component['qty'],payment=0,gross=0,orders=0)])
                child.pop('catalog_component_plan',None)
                child.pop('catalog_verified_identity',None)
                child.pop('catalog_requires_source_options',None)
                c = canonicalize([child],snapshot,rules)[0][0]
                mapped.append(c)
            # No partial set allocation: every component must be a verified physical SKU.
            if not mapped or any(c.get('catalog_status') != 'matched' for c in mapped):
                continue
            children.extend(mapped)
            resolved.add(date)
            audit.append(dict(source_index=index,date=date,parent=original['name'],
                              source_qty=days[0].get('qty',0),
                              components=[dict(name=c['catalog_name'],qty=c['qty'],key=c['catalog_key']) for c in mapped]))
        if not children:
            output.append(original)
            continue
        for d in parent.get('daily',[]):
            if d['date'] in resolved:
                d['qty'] = 0
        parent['catalog_component_parent_index'] = index
        for child in children:
            child['catalog_component_parent_index'] = index
        parent['qty'] = sum(float(d.get('qty',0)) for d in parent.get('daily',[]))
        if not parent['qty']:
            parent.update(source_type='정산조정',match_status='비상품',catalog_status='adjustment',
                          name=original['name']+' 구성품 합산 결제액 (금액 배분 제외)',stock_qty=0)
        elif original.get('catalog_requires_source_options'):
            parent.update(catalog_status='unresolved',stock_qty=0)
        output.append(parent)
        output.extend(children)
    for field in ('payment','gross','orders'):
        def totals(rr):
            result = collections.defaultdict(float)
            for r in rr:
                for d in r.get('daily',[]):
                    result[(r.get('retailer'),d['date'])] += float(d.get(field,0) or 0)
            return dict(result)
        assert totals(rows) == totals(output), 'Component view changed financial totals'
    return output, audit
