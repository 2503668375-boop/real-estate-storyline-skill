#!/usr/bin/env python3
"""11.4 隔离回归。教学素材仅用于验证登记规则，不代表来源或策略真实。"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('depth', ROOT / '测试11_3论证展开.py')
depth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(depth)
read, write = depth.read, depth.write
audit = depth.base.base.audit.audit
CARD = '项目决策卡.json'
CONTENT = '页面内容记录.json'


class GateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name)
        depth.fixture(self.p)
        self.card = read(self.p, CARD)
        self.data = {'用地面积_㎡': 10000, '容积率': 3, '计容总建面_㎡': 30000,
                     '商品可售建面_㎡': 22000, '回迁面积_㎡': 6000, '公配面积_㎡': 2000}
        self.site = {'指标底数': self.data, '四层透视': {
            '权属指标': '住宅用地含回迁六千平方米', '红线与四至界面': '东侧临学校，南侧有高架',
            '景观视野高度分界': '南向12至15层需复核遮挡', '分期与建筑抓手': '首期独立设置消防环道'}}
        self.card.update({'技能版本': '11.4', '项目本体': self.site})

    def check(self, reason=None):
        write(self.p, CARD, self.card)
        result = audit(self.p)
        self.assertEqual(result['机器检查'], '未通过' if reason else '通过', result['失败'])
        if reason:
            self.assertIn(reason, str(result['失败']))
        return result

    def command(self, tool, *args, code=0):
        result = subprocess.run([sys.executable, str(ROOT / (tool + '.py')), '--目录', str(self.p), *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def graphic(self):
        depth.base.graphic(self.p)
        depth.fixture(self.p)
        self.card['交付责任'].append('图文提案')
        self.card['需输出模块'].append('成品')
        return read(self.p, CONTENT)

    def test_full_and_preflight(self):
        parts = self.check()['分项']
        self.assertEqual(parts['正文关联检查'], '通过')
        self.assertIn('文学与去AI', parts)
        self.assertEqual(parts['项目本体']['理论计容'], 30000)
        self.assertEqual(parts['项目本体']['偏差百分比'], 0)
        report = json.loads(self.command('审查11版交付', '--仅验本体'))
        self.assertEqual(report['分项']['项目本体'], parts['项目本体'])

    def test_inherited_checks(self):
        for name in ('表达验收.json', '论证展开审阅.json'):
            with self.subTest(name=name):
                original = read(self.p, name)
                write(self.p, name, dict(original, SHA256='stale'))
                self.check('未指向同一版正文')
                write(self.p, name, original)

    def test_wrong_area(self):
        self.data.update({'计容总建面_㎡': 10000, '商品可售建面_㎡': 2000})
        self.site['物理口径说明'] = '请填写合宗原因'
        self.assertEqual(self.check('超过5%')['分项']['项目本体']['偏差百分比'], 200)

    def test_explanation(self):
        self.data['用地面积_㎡'] = 9000
        self.site['物理口径说明'] = '合宗后另有东地块计容3000㎡，待核批文'
        result = self.check()
        self.assertIn('超过5%', str(result['提示']))
        self.assertEqual(result['分项']['项目本体']['状态'], '待核验')

    def test_threshold_inclusive(self):
        self.data.update({'容积率': 3.15, '回迁面积_㎡': 7500})
        self.assertEqual(self.check()['分项']['项目本体']['状态'], '通过')

    def test_oversale_never_waived(self):
        self.data['商品可售建面_㎡'] = 30001
        self.site['物理口径说明'] = '另有地下计容面积'
        self.check('商品可售建面超过')

    def test_sum_and_explanation(self):
        self.data['回迁面积_㎡'] = 7501
        self.check('超过计容总建面的105%')
        self.data['物理口径说明'] = '公配面积包含地下非计容车库'
        self.assertIn('105%', str(self.check()['提示']))

    def test_null_and_missing(self):
        self.data['用地面积_㎡'] = None
        result = self.check()
        self.assertIn('待核验规划公示', str(result['提示']))
        self.assertIsNone(result['分项']['项目本体']['理论计容'])
        self.data.pop('用地面积_㎡')
        self.check('指标底数缺少')

    def test_malformed_values(self):
        for k in self.data:
            original = self.data[k]
            for bad in (-1, True, '100', float('nan'), float('inf'), []):
                with self.subTest(field=k, bad=bad):
                    self.data[k] = bad
                    self.check(k + '须为非负有限数字')
            self.data[k] = original

    def test_required_site(self):
        self.card.pop('项目本体')
        self.check('项目本体缺失')

    def test_layers(self):
        for x in (' ', '待填写', '填写权属和商回构成', '暂无资料', None):
            with self.subTest(text=x):
                self.site['四层透视']['权属指标'] = x
                self.check('四层透视·权属指标')

    def test_specialist_scope(self):
        self.card.update({'交付责任': ['专项建议'], '需输出模块': ['价值']})
        self.site.pop('四层透视')
        self.check()
        self.data['容积率'] = -1
        self.check('容积率须为')
        self.card.pop('项目本体')
        self.check()

    def test_finance_scope(self):
        self.card.update({'交付责任': ['专项建议'], '需输出模块': ['经营']})
        write(self.p, '经营价格底稿.json', depth.base.base.model())
        self.data['公配面积_㎡'] = -1
        self.check('公配面积_㎡须为')

    def test_fact_source(self):
        doc = self.graphic()
        doc['页面'][0]['视觉责任'] = '事实证据'
        for kind, origin in [('航拍','创意示意'), ('关系示意','合成教学'), ('品牌素材','项目事实'), ('概念图','项目事实')]:
            with self.subTest(kind=kind):
                doc['素材'][0].update({'类型': kind, '来源性质': origin})
                write(self.p, CONTENT, doc)
                self.check('事实证据须至少')
        doc['素材'].append(dict(doc['素材'][0], ID='A2', 类型='图纸', 来源性质='项目事实'))
        doc['页面'][0]['素材ID'].append('A2')
        write(self.p, CONTENT, doc)
        self.check()

    def test_map_relabel(self):
        doc = self.graphic()
        self.check()  # 合成教学用于关系解释仍有效
        doc['素材'][0].update({'类型': '航拍', '来源性质': '创意示意'})
        for field in ('标题', '图文作用'):
            for title in ('区位图', '红线图', '位置图', '控规', '竞品分布'):
                with self.subTest(field=field, title=title):
                    doc['页面'][0].update({'标题':'归家路径','图文作用':'说明路径',field:title})
                    write(self.p, CONTENT, doc)
                    self.check('须绑定真实图源')

    def test_map_mixed_decoration(self):
        doc = self.graphic()
        doc['页面'][0]['标题'] = '区位图'
        doc['素材'].append(dict(doc['素材'][0], ID='A2', 类型='品牌素材', 来源性质='项目事实'))
        doc['页面'][0]['素材ID'].append('A2')
        write(self.p, CONTENT, doc)
        self.check('须绑定真实图源')
        doc['素材'][1]['类型'] = '图纸'
        write(self.p, CONTENT, doc)
        self.check()

    def test_initialization(self):
        self.command('初始化项目', '--覆盖')
        card = read(self.p, CARD)
        self.assertEqual((card['版本'], card['技能版本']), ('11.0','11.4'))
        self.assertEqual(card['项目本体']['指标底数'], dict.fromkeys(self.data))
        text = (self.p / '方案正文.md').read_text()
        self.assertLess(text.index('二、项目本体底数验算与四层微观透视'), text.index('三、市场'))
        r = json.loads(self.command('审查11版交付', '--仅验本体', code=1))
        self.assertEqual(len([e for e in r['失败'] if '四层透视' in e]), 4)

    def test_refresh(self):
        self.graphic()
        ledger = (self.p / '证据台账.json').read_bytes()
        for name in ('稿件.txt', '试样.html', '示意.svg'):
            with (self.p / name).open('a') as f:
                f.write('变更')
        output = self.command('初始化项目', '--刷新指纹')
        for name in ('表达验收.json','论证展开审阅.json','成品验收.json',CONTENT):
            self.assertIn(name, output)
        self.assertEqual((self.p / '证据台账.json').read_bytes(), ledger)
        self.check()
        self.assertIn('更新 0 项', self.command('初始化项目', '--刷新指纹'))

    def test_refresh_missing(self):
        doc = self.graphic()
        doc['素材'][0]['文件'] = '不存在.svg'
        write(self.p, CONTENT, doc)
        self.assertIn('跳过', self.command('初始化项目', '--刷新指纹'))
        self.assertEqual(read(self.p, CONTENT), doc)

    def test_outline(self):
        write(self.p, CARD, self.card)
        self.command('生成汇报大纲')
        text = (self.p / '汇报结构稿.md').read_text()
        page = text.split('## P02 项目本体底数验算与四层微观透视')[1].split('## P03')[0]
        for key in ['理论计容 30000', '图示任务', *self.site['四层透视'].values()]:
            self.assertIn(key, page)
        self.assertIn('## P03 项目特征', text)

    def test_review_status(self):
        review = {'状态':'已完成（作者自审）', '复核人':'示范者', '日期':'2026-09-09', '意见':'仅演示复核字段'}
        self.card['策略复核'] = review
        self.assertIn('尚无独立复核', str(self.check()['提示']))
        for state in ('已复核', '已完成（独立复核）'):
            review['状态'] = state
            self.assertNotIn('尚无独立复核', str(self.check()['提示']))

    def test_partial_overflow(self):
        self.data.update({'公配面积_㎡': None, '回迁面积_㎡': 20000})
        result = self.check('超过计容总建面的105%')['分项']['项目本体']
        self.assertEqual(result['已知分项合计'], 42000)
        self.assertIsNone(result['分项合计'])
        self.site['物理口径说明'] = '回迁面积含另宗地安置房12000㎡，待复核分宗表'
        self.assertIn('105%', str(self.check()['提示']))

    def test_single_non_sale_overflow(self):
        self.data['商品可售建面_㎡'] = None
        for key in ('回迁面积_㎡', '公配面积_㎡'):
            with self.subTest(key=key):
                self.data.update({'回迁面积_㎡': None, '公配面积_㎡': None, key: 31501})
                self.check('超过计容总建面的105%')
                self.data[key] = 31500
                self.assertEqual(self.check()['分项']['项目本体']['已知分项合计'], 31500)

    def test_partial_zero_and_sale(self):
        self.data.update({'计容总建面_㎡': 0, '回迁面积_㎡': None, '公配面积_㎡': None})
        self.site['物理口径说明'] = '已申报地下配套另计建筑面积'
        self.check('商品可售建面超过')
        self.data['商品可售建面_㎡'] = None
        self.assertIsNone(self.check()['分项']['项目本体']['已知分项合计'])
        self.site.pop('物理口径说明')
        self.data['回迁面积_㎡'] = 1
        self.check('超过计容总建面的105%')

    def test_known_pair_without_sale(self):
        self.data.update({'商品可售建面_㎡': None, '回迁面积_㎡': 20000, '公配面积_㎡': 11501})
        self.check('超过计容总建面的105%')
        self.data['公配面积_㎡'] = 11500
        self.check()

    def test_conditional_chinese(self):
        self.site['四层透视'].update({
            '权属指标': '公配指标待补充公示，当前暂按2000㎡测算，若超3000㎡须重排低区',
            '分期与建筑抓手': '北侧车库坡道待完善施工图后核验，目前按双坡道控净高'})
        self.check()

    def test_placeholder_instructions(self):
        for text in ('待填', '待补', '待完善', '待补充公示', '待补充具体内容', '待核验', '暂缺资料', '（待填写说明）',
                     '权属指标待补充', 'TODO 2000㎡', 'TBD 3000㎡', '请补充权属情况', '写清项目指标'):
            with self.subTest(text=text):
                self.site['四层透视']['权属指标'] = text
                self.check('四层透视·权属指标')

    def test_percent_display(self):
        for total, ratio, label in [(29000, 3, '3.45%'), (30000, 3, '0%'), (30000, 3.15, '5%'),
                                    (30000, 3.03, '1%'), (None, 3, '暂不能计算')]:
            with self.subTest(total=total, ratio=ratio):
                self.data.update({'计容总建面_㎡': total, '容积率': ratio})
                report = self.check()
                if total == 29000:
                    self.assertAlmostEqual(report['分项']['项目本体']['偏差百分比'], 100 / 29)
                self.command('生成汇报大纲')
                page = (self.p / '汇报结构稿.md').read_text().split('## P02')[1].split('## P03')[0]
                self.assertIn('相对偏差 ' + label + '，', page)

    def test_preflight_missing_lists(self):
        for missing in (False, True):
            card = dict(self.card)
            for key in ('交付责任', '需输出模块'):
                if missing:
                    card.pop(key)
                else:
                    card[key] = None
            write(self.p, CARD, card)
            result = json.loads(self.command('审查11版交付', '--仅验本体'))
            self.assertEqual(result['分项']['项目本体']['状态'], '通过')

    def test_preflight_one_full_list_suffices(self):
        self.site['四层透视']['权属指标'] = '待完善'
        for key in ('交付责任', '需输出模块'):
            write(self.p, CARD, {**self.card, key: None})
            result = json.loads(self.command('审查11版交付', '--仅验本体', code=1))
            self.assertIn('四层透视·权属指标', str(result['失败']))

    def test_previous_versions(self):
        self.card.pop('项目本体')
        for v in ('11.3','11.2','11.1'):
            self.card['技能版本'] = v
            if v == '11.1':
                self.card.pop('交付责任')
                self.card['需输出模块'] = ['价值']
            self.assertNotIn('项目本体', self.check()['分项'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
