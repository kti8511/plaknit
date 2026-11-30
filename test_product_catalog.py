import copy
import unittest
from product_catalog import canonicalize

class CatalogTests(unittest.TestCase):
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
        self.assertEqual(out[0]['catalog_status'], 'unresolved')
        self.assertEqual(r, before)
        self.assertEqual(out[0]['daily'], r['daily'])

    def test_option_embedded_color(self):
        r = self.row()
        r.update(color='',size='블랙 L')
        out, _ = canonicalize([r], self.snapshot, [])
        self.assertEqual(out[0]['catalog_key'],'L')

if __name__ == '__main__':
    unittest.main()
