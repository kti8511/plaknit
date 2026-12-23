import copy
import unittest
from product_catalog import canonicalize

class CatalogTests(unittest.TestCase):
    def test_soft_jogger_is_not_regular_and_basic_qualifier_is_optional(self):
        snapshot={'products':[dict(key='soft',name='TECH SWEAT 피그먼트 소프트 빈티지 조거팬츠(베이직)_DEEP CHARCOAL_L',barcode='s',stock=7),
                              dict(key='regular',name='TECH SWEAT 피그먼트 빈티지 조거팬츠 (베이직)_DEEP CHARCOAL_L',barcode='r',stock=2)]}
        row=dict(name='TECH SWEAT 피그먼트 소프트 빈티지 조거팬츠 딥차콜',color='',size='L',qty=1)
        out,_=canonicalize([row],snapshot,[])
        self.assertEqual(out[0]['catalog_key'],'soft')

    def test_bundle_components_preserve_money_return_sign_and_physical_stock(self):
        from product_catalog import inventory_sales_view
        row=dict(name='[2PACK] 셔츠',color='블랙, 화이트',size='2XL',retailer='A',qty=-1,payment=-100,
                 daily=[dict(date='2026-11-01',qty=-1,payment=-100,orders=-1)])
        snapshot={'products':[dict(key='b',name='셔츠_BLACK_XXL',barcode='b',stock=7),
                              dict(key='w',name='셔츠_WHITE_XXL',barcode='w',stock=8)]}
        original=copy.deepcopy(row)
        out,audit=inventory_sales_view([row],snapshot,[])
        self.assertEqual(row,original)
        self.assertEqual(sum(r['qty'] for r in out),-2)
        self.assertEqual(sum(r['payment'] for r in out),-100)
        self.assertEqual([c['qty'] for c in audit[0]['components']],[-1,-1])
        self.assertEqual(snapshot['products'][0]['stock'],7)
        row['source_type']='팩분해'
        self.assertEqual(inventory_sales_view([row],snapshot,[])[1],[])

    def test_explicit_quantities_split_without_pack_multiplication(self):
        from product_catalog import inventory_sales_view
        row=self.row()
        row.update(size='L 1개 / XXL 1개')
        out,audit=inventory_sales_view([row],self.snapshot,[])
        self.assertEqual(len(audit),1)
        self.assertEqual(sum(r['qty'] for r in out),2)
        self.assertEqual({r['catalog_size'] for r in out if r.get('catalog_bundle_component')},{'L','2XL'})

    def test_verified_one_plus_one_different_sizes(self):
        from product_catalog import inventory_sales_view
        snapshot={'products':[dict(key='l',name='하프집 L',barcode='PD4TZM01BLK000L',stock=7),
                              dict(key='x',name='하프집 2XL',barcode='PD4TZM01BLK02XL',stock=8)]}
        row=dict(name='하프집',color='',size='L 2XL',qty=1,payment=80,retailer='A',
                 daily=[dict(date='2026-02-02',qty=1,payment=80)],catalog_component_plan=[dict(date='2026-02-02',components=[
                     dict(name='하프집',color='BLACK',size=s,qty=1) for s in ('L','2XL')])])
        out,audit=inventory_sales_view([row],snapshot,[])
        self.assertEqual(len(audit),1)
        self.assertEqual(sum(r['qty'] for r in out),2)
        self.assertEqual(sum(r['payment'] for r in out),80)

    def test_different_sizes_never_fall_back_to_old_standard(self):
        r=dict(name='셔츠',color='블랙',size='L 2XL',standard_name='셔츠_BLACK_L',qty=1,payment=100)
        out,_=canonicalize([r],{'products':[dict(key='L',name='셔츠_BLACK_L',barcode='L',stock=5)]},[])
        self.assertEqual(out[0]['catalog_status'],'unresolved')
        self.assertEqual(out[0]['catalog_reason'],'복수 사이즈 원본 확인 필요')

    def test_joined_korean_color_and_apostrophe(self):
        r=dict(name='퀵드라이 RUNNERS FEET 티셔츠 코발트',color='2XL',size='',qty=1,payment=100)
        s={'products':[dict(key='P',name="퀵드라이 RUNNER'S FEET 티셔츠 코발트 2XL",barcode='P',stock=5)]}
        out,_=canonicalize([r],s,[])
        self.assertEqual(out[0]['catalog_key'],'P')
        r=dict(name='트래블러티셔츠',color='',size='',standard_name='트래블러티셔츠블랙-L',qty=1)
        s={'products':[dict(key='T',name='트래블러티셔츠_BLACK_L',barcode='T',stock=3)]}
        out,_=canonicalize([r],s,[])
        self.assertEqual(out[0]['catalog_key'],'T')
    def test_size_in_color_column_wins_over_old_wrong_standard(self):
        r=dict(name='TECH SWEAT 피그먼트 후드집업 차콜',color='2XL',size='',
               standard_name='TECH SWEAT 피그먼트 후드집업 차콜 L',qty=1,payment=127136)
        snapshot={'products':[
            dict(key='L',name='TECH SWEAT 피그먼트 후드집업 차콜 L',barcode='L',stock=8),
            dict(key='2XL',name='TECH SWEAT 피그먼트 후드집업 차콜 2XL',barcode='2XL',stock=5)]}
        out,_=canonicalize([r],snapshot,[])
        self.assertEqual(out[0]['catalog_key'],'2XL')
        self.assertEqual(out[0]['qty'],1)
        self.assertEqual(out[0]['payment'],127136)

    def setUp(self):
        self.snapshot = {'products': [
            dict(key='L', name='셔츠_BLACK_L', barcode='S1', stock=8),
            dict(key='XL', name='셔츠_BLACK_XXL', barcode='S2', stock=12),
            dict(key='4XL', name='셔츠_BLACK_4XL', barcode='S3', stock=7),
            dict(key='G', name='셔츠_LIGHTGREY_L', barcode='S4', stock=5),
        ]}

    def row(self, **kw):
        return dict(name='셔츠', color='블랙', size='L', qty=2, payment=100, gross=120,
                    daily=[dict(date='2026-11-29', qty=2, payment=100)], **kw)

    def test_same_option_cross_channel_and_size_alias(self):
        a = self.row(retailer='자사몰')
        b = self.row(retailer='ABC')
        b.update(name='셔츠 BLACK', color='', size='L')
        out, _ = canonicalize([a,b], self.snapshot, [])
        self.assertEqual([r['catalog_key'] for r in out], ['L','L'])
        b.update(name='셔츠',color='BLACK',size='2XL')
        out, _ = canonicalize([b], self.snapshot, [])
        self.assertEqual(out[0]['catalog_name'], '셔츠_BLACK_XXL')

    def test_bad_old_stock_link_is_not_used(self):
        r = self.row(stock_barcode='S1', stock_name='셔츠_BLACK_L')
        r['size'] = '4XL'
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_key'], '4XL')

    def test_multi_option_missing_size_and_color_conflicts(self):
        r = self.row(option_quantities=[dict(color='블랙',size='L',qty=1),dict(color='블랙',size='2XL',qty=1)])
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_status'], 'multiple_options')
        r = self.row()
        r.update(color='멜란지그레이', size='L')
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_status'], 'unresolved')
        r.update(color='블랙', size='')
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_status'], 'unresolved')

    def test_duplicate_catalog_and_source_preservation(self):
        s = copy.deepcopy(self.snapshot)
        s['products'].append(dict(key='duplicate',name='셔츠_BLACK_L',barcode='S1',stock=99))
        r = self.row()
        before = copy.deepcopy(r)
        out, _ = canonicalize([r], s, [])
        self.assertEqual(out[0]['catalog_status'], 'matched')
        self.assertEqual(out[0]['stock_qty'], 107)
        self.assertEqual(out[0]['catalog_keys'], ['L','duplicate'])
        self.assertEqual(r, before)
        self.assertEqual(out[0]['daily'], r['daily'])

    def test_option_embedded_color(self):
        r = self.row()
        r.update(color='',size='블랙 L')
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_key'],'L')

    def test_inventory_hyphens_spaces_and_standard_options(self):
        s = {'products':[dict(key='P',name='셔츠_라이트 그레이-XXL',barcode='P1',stock=13)]}
        r = self.row()
        r.update(color='',size='',standard_name='셔츠_LIGHT GREY-2XL')
        out, _ = canonicalize([r], s, [])
        self.assertEqual(out[0]['catalog_key'],'P')
        self.assertEqual(out[0]['catalog_size'],'2XL')
        r['standard_name'] = '다른 상품_LIGHT GREY-2XL'
        out, _ = canonicalize([r], s, [])
        self.assertEqual(out[0]['catalog_status'],'unresolved')
        r.update(color='',size='라이트 그레이 2XL',standard_name='')
        out, _ = canonicalize([r], s, [])
        self.assertEqual(out[0]['catalog_key'],'P')

    def test_explicit_option_conflicts_not_overwritten(self):
        r = self.row()
        r.update(size='4XL',standard_name='셔츠_BLACK_L')
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_key'],'4XL')

    def test_multi_option_view_preserves_money_and_quantity(self):
        import tempfile
        import json
        from pathlib import Path
        from product_catalog import load_catalog
        r = self.row(option_quantities=[dict(color='블랙',size='L',qty=1),dict(color='블랙',size='2XL',qty=1)])
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/'inventory_snapshot.json').write_text(json.dumps(self.snapshot),encoding='utf8')
            out, report = load_catalog([r],root)
        components = [x for x in out if x.get('catalog_quantity_component')]
        self.assertEqual(len(components),2)
        self.assertEqual({x['catalog_key'] for x in components},{'L','XL'})
        self.assertEqual(sum(x['qty'] for x in out),2)
        self.assertEqual(sum(x['payment'] for x in out),100)
        groups = {x['catalog_key']:x for x in out if x.get('catalog_status')=='matched'}
        self.assertEqual(sum(x['stock_qty'] for x in groups.values()),32)
        self.assertEqual(report['option_source_rows'],1)

    def test_verified_channel_id_bridges_name_but_reused_id_does_not(self):
        a = self.row(retailer='A',mall_no='123')
        b = self.row(retailer='A',mall_no='123')
        b.update(name='판매처 변경 명칭',standard_name='셔츠_BLACK_L')
        out, _ = canonicalize([a,b],self.snapshot,[])
        self.assertEqual(out[1]['catalog_key'],'L')
        self.assertEqual(out[1]['catalog_method'],'verified_channel_product_id')
        b['retailer']='B'
        out, _ = canonicalize([a,b],self.snapshot,[])
        self.assertEqual(out[1]['catalog_status'],'unresolved')

    def test_one_size_goods_match_but_missing_color_is_not_guessed(self):
        snapshot={'products':[dict(key='cap',name='나일론 리플렉티브 심볼 볼캡',barcode='c',stock=7),
                              dict(key='pink',name='스포츠 러닝 크루삭스(가제)_핑크',barcode='p',stock=3),
                              dict(key='lime',name='스포츠 러닝 크루삭스(가제)_라임',barcode='l',stock=4)]}
        rules=[dict(name='리플렉티브 심볼 볼캡',color='블랙',size='FREE',stock_name='나일론 리플렉티브 심볼 볼캡')]
        rows=[dict(name='리플렉티브 심볼 볼캡',color='블랙',size='FREE',qty=1),
              dict(name='스포츠 러닝 크루삭스',color='핑크',size='',qty=1),
              dict(name='스포츠 러닝 크루삭스',color='',size='라임',qty=1),
              dict(name='스포츠 러닝 크루삭스',color='',size='',qty=15)]
        out,_=canonicalize(rows,snapshot,rules)
        self.assertEqual([r.get('catalog_key') for r in out],['cap','pink','lime',None])

    def test_dictionary_option_quantities_are_read(self):
        from product_catalog import option_list
        self.assertEqual(option_list({'블랙 : XL':4,'XL : 블랙':1,'2XL':1}),
                         [dict(color='블랙',size='XL',qty=4),dict(color='블랙',size='XL',qty=1),dict(color='',size='2XL',qty=1)])

if __name__ == '__main__':
    unittest.main()
