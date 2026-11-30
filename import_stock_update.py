"""Import a WMS total-stock file using the shared option-safe catalog matcher."""
import argparse
from pathlib import Path
from product_catalog import norm, parse
from reconcile_inventory import update_inventory

def latest_stock_file():
    files = [p for p in (Path.home()/'Desktop').glob('*재고조회*.xlsx') if not p.name.startswith('~$')]
    if not files:
        raise FileNotFoundError('재고조회 파일을 찾지 못했습니다.')
    return max(files, key=lambda p:p.stat().st_mtime)

def match_running_singlet(item, stock_rows):
    base = 'ICE LITE 초냉감 러닝 나시'
    identity = parse(item.get('name'),item.get('color'),item.get('size'))
    if identity[0] != norm(base):
        return False, None
    matches = [r for r in stock_rows if parse(r['outbound_name']) == identity]
    if len(matches) != 1:
        return True, None
    row = dict(matches[0])
    row['used_keys'] = [norm(row.get('barcode')),norm(row['outbound_name'])]
    return True, row

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stock_file',nargs='?')
    parser.add_argument('--stock-column',choices=['총재고'],default='총재고')
    args = parser.parse_args()
    update_inventory(Path(args.stock_file) if args.stock_file else latest_stock_file())

if __name__ == '__main__':
    main()
