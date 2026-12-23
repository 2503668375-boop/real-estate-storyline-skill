#!/usr/bin/env python3
"""11.0–11.4 分项交付核验。机器检查与真人/市场验证状态分开。"""
import argparse
from decimal import Decimal
import datetime as dt
import hashlib
import importlib.util
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parent

class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.hidden=0
    def handle_starttag(self, tag, attrs):
        if tag in {'script','style'}: self.hidden+=1
    def handle_endtag(self, tag):
        if tag in {'script','style'} and self.hidden: self.hidden-=1
    def handle_data(self, data):
        if not self.hidden: self.parts.append(data)

def module(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

INDICATORS = ('用地面积_㎡', '容积率', '计容总建面_㎡', '商品可售建面_㎡', '回迁面积_㎡', '公配面积_㎡')
LAYERS = ('权属指标', '红线与四至界面', '景观视野高度分界', '分期与建筑抓手')


def substantive(value):
    if not isinstance(value, str):
        return False
    text = re.sub(r'\s+', '', value)
    if re.search(r'占位|请填|请补|TODO|TBD|^[(（【\[]?(填写|写明|写清|请说明|此处)', text, re.I):
        return False
    # 只剔除待办短语，保留同句中的临时取值、适用条件和改判动作。
    text = re.sub(r'待填(?:写)?|待补(?:充)?(?:公示)?|待完善|待核验|暂缺', '', text)
    if re.fullmatch(r'[（(【\[]?(?:暂无|待定|待确认|待核实|待公示|未提供|待查|未明确|未公示|待规划公示|待进一步核实)?'
                    r'(?:相关|具体|详细|项目|规划|指标|后续)*(?:资料|数据|信息|说明|公示|内容|情况|条件|后确认|后补充|施工图)?[）)】\]。…]*', text):
        return False
    words = re.sub(r'[^\w]+', '', text).lower()
    return (len(words) >= 4 and len(set(words)) >= 3 and re.search(r'[a-z一-龥]', words) is not None
            and words not in {'暂未公示','暂无数据','暂无资料','待核实','待核验','有待确认','待规划公示','待进一步核实','null','none'}
            and words not in LAYERS)


def needs_full_site(card):
    responsibilities = card.get('交付责任')
    modules = card.get('需输出模块')
    return ((isinstance(responsibilities, list) and '完整故事线' in responsibilities)
            or (isinstance(modules, list) and '故事线' in modules))


def check_site(site, full=True):
    """同一份验算结果用于验收与汇报。未知量不按零计算。"""
    errors, notices = [], []
    result = {'理论计容': None, '偏差百分比': None, '分项合计': None, '已知分项合计': None, '失败': errors, '提示': notices}
    if not isinstance(site, dict):
        errors.append('项目本体缺失或不是对象')
        result['状态'] = '未通过'
        return result
    data = site.get('指标底数')
    if not isinstance(data, dict):
        errors.append('项目本体缺少指标底数对象')
        data = {}
    values, unknown = {}, []
    for key in INDICATORS:
        x = data.get(key)
        if key not in data:
            errors.append('指标底数缺少' + key + '，未公示请显式填 null')
        elif x is None:
            unknown.append(key)
        elif type(x) not in (float, int) or not Decimal(str(x)).is_finite() or x < 0:
            errors.append(key + '须为非负有限数字或 null')
        else:
            values[key] = Decimal(str(x))
    if unknown:
        notices.append('待核验规划公示：' + '、'.join(unknown) + '，相关算式暂不能核全')
    note = site.get('物理口径说明') or data.get('物理口径说明')
    def discrepancy(message):
        if substantive(note):
            notices.append(message + '，请复核物理口径说明：' + note)
        else:
            errors.append(message + '，须核对规划公示或补充实质物理口径说明')

    def number(x):
        # 保证极大值也能以合法 JSON 输出。
        return float(x) if x.adjusted() < 308 else str(x)

    land, ratio, total, sale, relocation, public = (values.get(k) for k in INDICATORS)
    if land is not None and ratio is not None:
        expected = land * ratio
        result['理论计容'] = number(expected)
        if total and land and ratio:
            delta = abs(expected - total)
            pct = delta * 100 / total
            result['偏差百分比'] = number(pct)
            if delta > total * Decimal('0.05'):
                discrepancy(f'用地面积×容积率为{expected}㎡，与计容总建面{total}㎡偏差{pct:.4f}%（超过5%）')
    if any(x == 0 for x in (land, ratio, total)):
        notices.append('用地面积、容积率或计容总建面为零，未作相对偏差判断，请核对规划公示')
    # 已知面积是总和的下限，缺项不能抵消已经发生的超额。
    known = [x for x in (sale, relocation, public) if x is not None]
    parts = sum(known, Decimal('0'))
    if known:
        result['已知分项合计'] = number(parts)
    if len(known) == 3:
        result['分项合计'] = result['已知分项合计']
    if total is not None:
        if sale is not None and sale > total:
            errors.append('商品可售建面超过计容总建面，口径说明不能豁免')
        if (relocation is not None or public is not None) and parts > total * Decimal('1.05'):
            discrepancy(f'已知分项合计{parts}㎡（已填{len(known)}/3项），超过计容总建面的105%')
    if full:
        layers = site.get('四层透视')
        for key in LAYERS:
            if not isinstance(layers, dict) or not substantive(layers.get(key)):
                errors.append('四层透视·' + key + '须写具体事实或条件区间，不得留空或使用占位语')
    result['状态'] = '未通过' if errors else ('待核验' if notices else '通过')
    return result


def audit(folder):
    folder=Path(folder)
    errors=[]; warnings=[]; sections={}
    def read(name):
        try:
            obj=json.loads((folder/name).read_text(encoding='utf-8'))
            if not isinstance(obj,dict): raise ValueError('顶层须为对象')
            return obj
        except (OSError,ValueError) as exc:
            errors.append(name+'：'+str(exc)); return {}
    def require(row, fields, label):
        if not isinstance(row,dict):
            errors.append(label+'须为对象'); return False
        for key in fields:
            if key not in row or row[key] is None or row[key]=='' or row[key]==[]:
                errors.append(label+'缺少'+key)
        return True
    card=read('项目决策卡.json')
    require(card,['版本','项目','基准日','阶段','本轮任务','目标优先级','可改项','锁定项','需输出模块','责任人与权限','决策状态'], '项目决策卡')
    if card.get('版本')!='11.0': errors.append('项目决策卡版本须为11.0')
    try:
        asof=dt.date.fromisoformat(card.get('基准日',''))
        if asof>dt.date.today(): errors.append('项目基准日在未来')
    except (ValueError,TypeError):
        errors.append('项目基准日无效'); asof=dt.date.today()
    modes=card.get('需输出模块',[])
    if not isinstance(modes,list) or not modes or any(x not in {'市场','经营','价值','操盘','成品','故事线'} for x in modes):
        errors.append('需输出模块无效'); modes=[]
    version = card.get('技能版本')
    if version == '11.4':
        full = needs_full_site(card)
        if full or ('项目本体' in card and {'价值', '经营'}.intersection(modes)):
            site = check_site(card.get('项目本体'), full)
            sections['项目本体'] = site
            errors.extend(site['失败'])
            warnings.extend(site['提示'])
    ledger=read('证据台账.json')
    records=ledger.get('证据',[])
    if not isinstance(records,list) or not records:
        errors.append('证据台账须有证据列表'); records=[]
    indexed={}
    for n,e in enumerate(records,1):
        label='证据'+str(n)
        if not require(e,['ID','主张','类型','状态','日期','适用范围','来源文件'],label): continue
        eid=e.get('ID')
        if not isinstance(eid,str) or eid in indexed: errors.append(label+'ID无效或重复'); continue
        indexed[eid]=e
        if e.get('状态') not in {'已核验','待核验','冲突','估算','已失效'}: errors.append(label+'状态无效')
        try:
            if dt.date.fromisoformat(e.get('日期',''))>asof: errors.append(label+'证据日期晚于基准日')
        except (ValueError,TypeError): errors.append(label+'日期无效')
        p=Path(e.get('来源文件') or '__missing__')
        if not p.is_absolute(): p=folder/p
        if not p.is_file(): errors.append(label+'来源文件不存在')
        elif e.get('状态')=='已核验':
            require(e,['SHA256','原文摘录','核验人','核验日'],label)
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            if e.get('SHA256')!=digest: errors.append(label+'来源文件指纹不符')
            if p.suffix.lower() in {'.txt','.md','.csv','.json','.html'}:
                raw=p.read_text(encoding='utf-8',errors='replace')
                if str(e.get('原文摘录','')).strip() not in raw: errors.append(label+'摘录不在来源文件')
            try:
                check=dt.date.fromisoformat(e.get('核验日',''))
                if check>asof or check<dt.date.fromisoformat(e.get('日期','')): errors.append(label+'核验日时序错误')
            except (ValueError,TypeError): errors.append(label+'核验日无效')
        if e.get('状态')!='已核验': warnings.append(str(eid)+'为'+str(e.get('状态'))+'，限制依赖结论')
    def refs(row,label):
        ids=row.get('证据ID',[])
        if not isinstance(ids,list) or not ids: errors.append(label+'须引用证据ID'); return []
        absent=[x for x in ids if not isinstance(x,str) or x not in indexed]
        if absent: errors.append(label+'引用不存在的证据ID')
        evidence=[indexed[x] for x in ids if isinstance(x,str) and x in indexed]
        try:
            use=dt.date.fromisoformat(row.get('适用日',card.get('基准日','')))
            for e in evidence:
                if e.get('生效日') and use<dt.date.fromisoformat(e['生效日']): errors.append(label+'提前使用未生效证据')
                if e.get('失效日') and use>dt.date.fromisoformat(e['失效日']): errors.append(label+'使用已到期证据')
        except (ValueError,TypeError): errors.append(label+'适用/生效/失效日期无效')
        return evidence
    if '市场' in modes:
        market=folder/'市场数据包.json'
        errors.extend(module('审查市场数据包').审查(market))
        if market.is_file():
            d=read('市场数据包.json')
            for row in d.get('数据',[]):
                if isinstance(row,dict) and row.get('证据ID') not in indexed: errors.append('市场数据证据未登记台账')
        sections['市场']='结构与证据引用检查；未自动验证市场因果'
    result=None
    if '经营' in modes:
        business=read('经营价格底稿.json')
        try:
            result=module('经营与操盘工具').calculate(business)
            sections['经营']=result
            for sc in business.get('情景',[]):
                if not sc.get('参数证据ID'): warnings.append(str(sc.get('名称'))+'未列参数证据ID，数值仍需来源复核')
                else: refs({'证据ID':sc['参数证据ID'],'适用日':sc.get('适用日',card.get('基准日'))},'经营情景'+str(sc.get('名称')))
                if card.get('阶段') in {'拿地','投前','拿地/投前'} and ('损益' not in sc or '全投资现金流' not in sc):
                    errors.append('拿地/投前情景须有损益及全投资现金流，不能只交月度现金')
        except (ValueError,KeyError,TypeError) as exc: errors.append('经营计算：'+str(exc))
    if '价值' in modes:
        value=read('价值决策底稿.json')
        rows=value.get('价值',[])
        if not isinstance(rows,list) or not rows: errors.append('缺价值卡'); rows=[]
        for i,v in enumerate(rows,1):
            label='价值'+str(i)
            if not require(v,['ID','主张','角色','目标客户','客户任务','可用机制','竞争替代','客户代价','项目取舍','成本兑现','溢价状态','表达方向','验证计划','失效条件'],label): continue
            evidence=refs(v,label)
            if v.get('角色') not in {'成交门槛','选择优势','溢价理由','记忆表达'}: errors.append(label+'角色无效')
            if v.get('溢价状态') not in {'不主张','待验证','有条件证据'}: errors.append(label+'溢价状态无效')
            if v.get('溢价状态')=='有条件证据':
                require(v,['选择证据','支付证据ID'],label)
                pid=v.get('支付证据ID')
                p=indexed.get(pid,{}) if isinstance(pid,str) else {}
                if p.get('状态')!='已核验' or p.get('类型') not in {'交易行为','带价选择测试'}:
                    errors.append(label+'溢价缺已核验的交易行为或带价选择测试')
                if pid not in v.get('证据ID',[]): errors.append(label+'支付证据须纳入引用')
        sections['价值']='因果字段及证据引用检查；创意与支付效果需独立评价'
    if '操盘' in modes:
        play=read('操盘底稿.json')
        actions=play.get('动作',[])
        if not isinstance(actions,list) or not actions: errors.append('缺操盘动作'); actions=[]
        for i,a in enumerate(actions,1):
            label='动作'+str(i)
            if not require(a,['ID','目标库存','主障碍','目标客户','作用机制','基准','备选','执行步骤','预算成本','现金影响','负责人','授权状态','观察窗口','观察分母','加码条件','停止条件','恢复条件','副作用'],label): continue
            refs(a,label)
        recommendation=play.get('推荐情景')
        if result:
            sc=next((s for s in result['情景'] if s['名称']==recommendation),None)
            if sc is None: errors.append('操盘推荐情景未对应经营情景')
            elif not sc['资金可行']:
                if card.get('决策状态')=='已批准': errors.append('已批准情景资金不可行')
                if not play.get('资金补足条件'): errors.append('推荐情景有资金缺口却未列补足条件')
                else: warnings.append('推荐为资金补足后的条件方案，不能声称已经可执行')
        sections['操盘']='动作及数值关联检查；未代替审批或执行'
    if '成品' in modes:
        qa=read('成品验收.json')
        require(qa,['文件','格式','SHA256','审阅人','逐项检查','状态'],'成品验收')
        p=folder/str(qa.get('文件','__missing__'))
        if not p.is_file(): errors.append('成品文件不存在')
        elif hashlib.sha256(p.read_bytes()).hexdigest()!=qa.get('SHA256'): errors.append('成品指纹不符')
        if qa.get('状态')!='通过': warnings.append('成品仍待实际页面验收')
        for key in ['文字与事实','溢出遮挡','阅读顺序','图表口径']:
            if key not in qa.get('逐项检查',{}): errors.append('成品缺检查项：'+key)
        if qa.get('格式') in {'HTML','PPTX','PDF'}:
            pages=qa.get('页面',[])
            total=qa.get('总页数')
            if isinstance(total,bool) or not isinstance(total,int) or total<1 or not isinstance(pages,list) or total!=len(pages):
                errors.append('成品总页数与逐页记录不符')
            if not isinstance(pages,list) or not pages: errors.append('缺逐页截图记录')
            else:
                seen=set()
                for i,page in enumerate(pages,1):
                    if not isinstance(page,dict): errors.append('页图记录无效'); continue
                    if page.get('页码')!=i: errors.append('页码必须从1连续对应实际顺序')
                    p=folder/str(page.get('截图','__missing__'))
                    if not p.is_file() or p.stat().st_size<100: errors.append('页图缺失或无效'); continue
                    digest=hashlib.sha256(p.read_bytes()).hexdigest()
                    if digest!=page.get('SHA256'): errors.append('页图指纹不符')
                    if digest in seen: warnings.append('出现相同页图，需确认是否重复截图')
                    seen.add(digest)
        if qa.get('状态')=='通过' and any(x!='通过' for x in qa.get('逐项检查',{}).values()):
            errors.append('成品总状态通过但存在未通过的检查项')
        sections['成品']='核验文件与验收记录存在；视觉判断由记录责任人承担'
    if version in ('11.2','11.3','11.4'):
        module('审查故事线成果').audit_outputs(folder,card,set(indexed),errors,warnings,sections)
    elif '故事线' in modes:
        errors.append('故事线模块须使用技能版本11.2、11.3或11.4及对应交付责任')
    review=card.get('策略复核',{})
    if version in ('11.1','11.2','11.3','11.4') and ({'价值','故事线','成品'} & set(modes)):
        expression=read('表达验收.json')
        require(expression,['稿件文件','SHA256','复核人','复核类型','内容去AI','文学表达','重点句','修改记录','复述记录'],'表达验收')
        p=folder/str(expression.get('稿件文件','__missing__'))
        if not p.is_file(): errors.append('表达验收稿件不存在')
        else:
            if hashlib.sha256(p.read_bytes()).hexdigest()!=expression.get('SHA256'): errors.append('表达验收与当前稿件版本不一致')
            if p.suffix.lower() in {'.md','.txt','.html'}:
                raw=p.read_text(encoding='utf-8',errors='replace')
                if p.suffix.lower()=='.html':
                    parser=VisibleText();parser.feed(raw);raw=''.join(parser.parts)
                raw=re.sub(r'\s+','',raw)
                keylines=expression.get('重点句',[])
                if not isinstance(keylines,list) or any(not isinstance(x,str) or re.sub(r'\s+','',x) not in raw for x in keylines):
                    errors.append('重点句未对应实际稿件')
        if expression.get('复核类型') not in {'作者自审','独立代理','人工审阅','客户测试'}: errors.append('表达复核类型无效')
        if expression.get('内容去AI')!='通过' or expression.get('文学表达')!='通过': errors.append('内容去AI或文学表达尚未通过具名复核')
        if '成品' in modes:
            checks=qa.get('逐项检查',{})
            if checks.get('内容去AI')!='通过' or checks.get('页面去AI')!='通过': errors.append('成品尚未完成内容与页面去AI检查')
        sections['文学与去AI']= {'记录状态':'已读取','复核类型':expression.get('复核类型'),
                                '边界':'脚本核稿件与复核记录，不检测作者身份或生成AI率；语感和版式由实际审阅判断'}
    sections['策略复核']=review or {'状态':'未完成'}
    state = review.get('状态') if isinstance(review, dict) else None
    if state == '已完成（作者自审）':
        warnings.append('策略已完成作者自审，尚无独立复核，不能据此宣称市场或创意获认可')
    elif state in ('已复核', '已完成（独立复核）'):
        if review.get('复核类型') == '作者自审' or not all(
                isinstance(review.get(k), str) and review[k].strip() for k in ('复核人','日期','意见')):
            warnings.append('独立策略复核记录不完整或与作者自审冲突，请核对复核人、日期与意见')
    else:
        warnings.append('未记录已完成的策略复核，不能宣称独立复核通过')
    if not errors: warnings.append('机器通过只表示记录、引用与计算检查完成，不证明原文真实、市场效果、审美或发布许可')
    return {'版本':'11.0','机器检查':'未通过' if errors else '通过','失败':list(dict.fromkeys(errors)),
            '提示':list(dict.fromkeys(warnings)),'分项':sections}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--目录',type=Path,default=Path('.'));p.add_argument('--输出',type=Path);p.add_argument('--项目名')
    p.add_argument('--仅验本体', action='store_true', help='开工前只读决策卡，检查本体，不能代替最终验收')
    a=p.parse_args(argv)
    try:
        if a.仅验本体:
            card = json.loads((a.目录 / '项目决策卡.json').read_text(encoding='utf-8'))
            if not isinstance(card, dict) or card.get('技能版本') != '11.4' or card.get('版本') != '11.0':
                raise ValueError('本体预检需技能版本11.4、数据版本11.0的决策卡')
            full = needs_full_site(card)
            site = check_site(card.get('项目本体'), full)
            result = {'范围': '仅验项目本体，未做最终交付验收', '机器检查': '未通过' if site['失败'] else '通过',
                      '失败': site['失败'], '提示': site['提示'], '分项': {'项目本体': site}}
        else:
            result = audit(a.目录)
    except (ValueError,TypeError,KeyError,OSError) as exc:
        result={'机器检查':'未通过','失败':['输入结构异常：'+str(exc)]}
    text=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
    if a.输出: a.输出.write_text(text+'\n',encoding='utf-8')
    print(text)
    return 1 if result['机器检查']=='未通过' else 0
if __name__=='__main__': raise SystemExit(main())
