"""HSK 3.0 단어장(packs/hsk-*.json) 생성기 — 서재에서 골라 받는 팩

낱말 목록 : HSK 3.0 시험 대강(2025) 어휘 11,000 — https://github.com/ofou/hsk 의 词汇.csv (MIT)
            급별 새 낱말 300 / 200 / 500 / 1000 / 1600 / 1800 / 5600 (7~9급은 한 팩)
영어 뜻   : CC-CEDICT (CC BY-SA 4.0) — https://www.mdbg.net/chinese/dictionary?page=cc-cedict
            목록과 (간체, 병음)이 같은 항목의 뜻을 고르고 자를 뿐, 새로 쓰지 않는다.
            정자(번체)와 양사(CL:)도 같은 항목에서 가져와 팁에 적는다.
한국어 뜻 : 아직 없다(3Ls-local-packs/HSK-사전-계획.md 2단계). 지금 팩은 m.en 만 있어
            언어 선택 화면에는 설명 언어가 English 일 때만 나온다(서재에서 열면 English 로 바뀐다) — 엔진은 그대로.

병음 맞추기
  exact  목록 병음(성조 부호)과 CEDICT 병음(숫자 성조 → 부호로 바꿈)이 같다. 다음자(还 hái/huán)는 이것으로 가른다.
  loose  성조만 다르고, 그 간체의 CEDICT 읽기 중 성조를 뺀 꼴이 맞는 것이 하나뿐이다.
         목록은 一·不 를 변조대로 적는다(一路顺风 yílù / CEDICT yi1 lu4).
  ref    맞은 항목의 뜻이 「variant of …」「see …」뿐이면 가리키는 항목의 뜻을 쓴다(한 번만).
  못 찾음 위 어디에도 없으면 싣지 않고 --todo 파일로 뽑는다.

  python tools/hsk_build.py <词汇.csv> <cedict_ts.u8> [--todo 파일]
  다음에 python tools/catalog.py — 이 스크립트는 index.json 의 rev 를 채우지 않는다.
"""
import sys, os, re, csv, json, unicodedata, collections
sys.stdout.reconfigure(encoding='utf-8')

args = sys.argv[1:]
TODO = args[args.index('--todo') + 1] if '--todo' in args else None
if TODO: del args[args.index('--todo'):args.index('--todo') + 2]
VOCAB, CEDICT = args[0], args[1]
HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, '..', 'packs')

# ── 병음 ─────────────────────────────────────────────────────────────
MARKS = {'a': 'āáǎà', 'e': 'ēéěè', 'i': 'īíǐì', 'o': 'ōóǒò', 'u': 'ūúǔù', 'ü': 'ǖǘǚǜ'}
def mark(syl):
    """CEDICT 음절 하나 → 성조 부호. hao3 → hǎo, nu:3 → nǚ, r5 → r"""
    s = syl.lower().replace('u:', 'ü').replace('v', 'ü')
    m = re.fullmatch(r'([a-zü]+)([1-5])', s)
    if not m: return s
    base, tone = m.group(1), int(m.group(2))
    vowels = [i for i, c in enumerate(base) if c in MARKS]
    if tone == 5: return base
    if not vowels:                                         # 嗯 ng4 → ǹg — 모음 없는 음절은 n·m 에 붙인다
        i = next((j for j, c in enumerate(base) if c in 'nm'), None)
        if i is None: return base
        return unicodedata.normalize('NFC', base[:i + 1] + '\u0304\u0301\u030c\u0300'[tone - 1] + base[i + 1:])
    if 'a' in base: i = base.index('a')
    elif 'e' in base: i = base.index('e')
    elif 'ou' in base: i = base.index('o')
    else: i = vowels[-1]                                   # iu → u, ui → i
    return base[:i] + MARKS[base[i]][tone - 1] + base[i + 1:]

def norm(p):
    """목록 병음 → 비교용: 소문자, 음절 경계(’ - 공백) 없앰"""
    return unicodedata.normalize('NFC', re.sub(r"[\s’'\-·]", '', p.lower()))

TONE_MARKS = dict.fromkeys(map(ord, '̄́̌̀'))
def toneless(p):
    return unicodedata.normalize('NFC', unicodedata.normalize('NFD', p).translate(TONE_MARKS))

def ced_py(numbered):
    numbered = re.sub(r'([1-5])(?=[a-zA-Z])', r'\1 ', numbered)      # also pr. [hao3chu4] 처럼 붙여 쓴 것
    return norm(''.join(mark(s) for s in numbered.split()))

assert [mark(x) for x in ('hao3', 'nu:3', 'lu:e4', 'r5', 'gou3', 'liu2', 'gui4', 'xue2', 'ma5', 'ng2')] == \
       ['hǎo', 'nǚ', 'lüè', 'r', 'gǒu', 'liú', 'guì', 'xué', 'ma', 'ńg']
assert ced_py('hao3chu4') == 'hǎochù' and norm('ǹg') == ced_py('ng4')
assert norm('nǚ’ér') == 'nǚér' == ced_py('nu:3 er2') and norm('Ōuzhōu') == ced_py('Ou1 zhou1')
assert toneless('yílù') == toneless(ced_py('yi1 lu4')) == 'yilu' and toneless('nǚ') == 'nü'

# ── CC-CEDICT ─────────────────────────────────────────────────────────
LINE = re.compile(r'^(\S+) (\S+) \[([^\]]+)\] /(.*)/\s*$')
ALT = re.compile(r'(?:also|colloquial) pr\. ((?:\[[^\]]+\](?: or )?)+)')   # 好處 /also pr. [hao3chu4]/ · 血 /colloquial pr. [xie3] or [xue3]/
CED = collections.defaultdict(list)    # 간체 → [(정자, 병음, [뜻], {뜻풀이가 밝힌 다른 읽기}, 고유명사인가)]
for line in open(CEDICT, encoding='utf-8'):
    if line.startswith('#'): continue
    m = LINE.match(line)
    if not m: continue
    defs = m.group(4).split('/')
    alts = {ced_py(p) for d in defs for a in ALT.findall(d) for p in re.findall(r'\[([^\]]+)\]', a)}
    CED[m.group(2)].append((m.group(1), ced_py(m.group(3)), defs, alts, m.group(3)[:1].isupper()))   # 大學 [Da4 xue2] 「大學」(책) / [da4 xue2] 대학

NOISE = re.compile(r'^(surname \S+$|(old |archaic |erhua |Japanese |Korean )?variant of |see |also written |also pr\. |'
                   r'colloquial pr\. |used in |CL:|Taiwan pr\. |pr\. \[|erhua form of |abbr\. for |\(Tw\)|\(Note:)', re.I)
INLINE = re.compile(r'\s*\((?:Taiwan pr\.|also pr\.)[^)]*\)|^\(bound form\)\s*')
PAREN_CJK = re.compile(r'\s*\([^()]*[㐀-鿿][^()]*\)')   # (abbr. for 超級市場…) (CL:條|条…) (e.g. 發生問題…) — 참조·예문
WREF = re.compile(r'(?:[^\s|\[\]]+\|)?([^\s|\[\]]+)\[[^\]]+\]')     # 繁|简[py] → 简
REF = re.compile(r'(?:variant of|see|also written|erhua form of|abbr\. for) (?:[^|\[\s]+\|)?([^\[\s|]+)\[([^\]]+)\]')
CLF = re.compile(r'(?:[^|\[,]+\|)?([^\[,|]+)\[([^\]]+)\]')

def clean(defs):
    out = []
    for d in defs:
        if NOISE.match(d.strip()): continue
        d = INLINE.sub('', d)
        s = d
        while PAREN_CJK.search(s): s = PAREN_CJK.sub('', s)
        if not s.strip():                                # 뜻 전체가 괄호면(第 「(prefix indicating ordinal number, as in 第六…)」) 괄호만 푼다
            s = d.strip()[1:-1] if d.strip()[:1] == '(' and d.strip()[-1:] == ')' else d
        d = WREF.sub(r'\1', s).strip()
        if d and d not in out: out.append(d)
    return out

def classifiers(defs):
    cl = []
    for d in defs:
        for grp in re.findall(r'CL:([^)/]+)', d):
            for c, p in CLF.findall(grp):
                s = f'{c} {ced_py(p)}'
                if s not in cl: cl.append(s)
    return cl

def diff(a, b):
    return sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))

def prefer(hit, p):
    """목록 병음이 소문자면 고유명사 항목(대문자 병음)을 뺀다 — 둘 다 있을 때만"""
    same = [e for e in hit if e[4] == p[:1].isupper()]
    return same or hit

def lookup(word, pys):
    ents = CED.get(word, [])
    for p in pys:
        hit = [e for e in ents if norm(p) in (e[1], *e[3])]
        if hit: return prefer(hit, p), 'exact'
    for p in pys:                                   # 성조만 다르면 가장 가까운 읽기 — 그것이 하나일 때만
        q = norm(p)
        near = [e for e in ents if toneless(e[1]) == toneless(q)]
        if near:
            best = min(diff(e[1], q) for e in near)
            hit = [e for e in near if diff(e[1], q) == best]
            if len({e[1] for e in hit}) == 1: return prefer(hit, p), 'loose'
    if word.endswith('儿') and len(word) > 1:      # 口哨儿 — 儿化 꼴이 사전에 없으면 본꼴로
        hit, how = lookup(word[:-1], [re.sub(r'r$', '', p) for p in pys])
        if hit: return hit, how
    return [], ('ambiguous' if ents else 'none')

def resolve_ref(raw):
    """뜻이 다른 항목을 가리키기만 하면(variant of · erhua form of · abbr. for …) 그 항목의 뜻을 가져온다 (한 단계)"""
    for d in raw:
        m = REF.search(d)
        if m:
            ents = CED.get(m.group(1), [])
            target = [e for e in ents if e[1] == ced_py(m.group(2))] or (ents if len({e[1] for e in ents}) == 1 else [])
            got = clean([x for e in target for x in e[2]])
            if got: return got
    return []

assert clean(['(bound form) school', 'surname Xue', 'CL:個|个[ge4]', 'see 什麼|什么[shen2 me5]', 'to study',
              'surname and given name', 'you (informal, as opposed to courteous 您[nin2])', 'similar to modern 了[le5]',
              '(prefix indicating ordinal number, as in 第六[di4 liu4] "sixth")', '(Tw) abbr. for X']) == \
       ['school', 'to study', 'surname and given name', 'you', 'similar to modern 了', 'prefix indicating ordinal number, as in 第六 "sixth"']
assert classifiers(['CL:個|个[ge4],所[suo3]']) == ['个 gè', '所 suǒ'] and classifiers(['fish (CL:條|条[tiao2],尾[wei3])']) == ['条 tiáo', '尾 wěi']

# ── 뜻 고르기: 목록 품사로 순서만 정하고, 셋까지·길이 상한 ────────────────
def order(defs, pos):
    p = pos[:1]
    verb = lambda d: d.startswith('to ')
    clf = lambda d: 'classifier' in d or 'measure word' in d
    old = lambda d: 2 if re.match(r'\((literary|classical|archaic|old)\)', d) or '(original meaning)' in d else 0   # 革命 「(original meaning) …」
    if p == '动': key = lambda d: (0 if verb(d) else 1) + old(d)
    elif p == '量': key = lambda d: (0 if clf(d) else 1) + old(d)
    elif p: key = lambda d: (1 if verb(d) else 0) + (1 if clf(d) else 0) + old(d)
    else: key = old
    return sorted(defs, key=key)                    # sorted 는 안정 정렬 — 같은 순위 안에서는 CEDICT 순서

def gloss(defs, pos, k=3, limit=70):
    out = []
    for d in order(defs, pos):
        if not out and len(d) > limit:                    # 첫 뜻이 길면 「; 」 단위로 앞부분만
            parts = d.split('; '); d = parts[0]
            for x in parts[1:]:
                if len(d) + 2 + len(x) > limit: break
                d += '; ' + x
        elif out and (len(out) >= k or len('; '.join(out + [d])) > limit): break
        out.append(d)
    return '; '.join(out)

assert gloss(['cheap', 'to cheapen'], '形') == 'cheap; to cheapen'
assert gloss(['book', 'classifier for books'], '量') == 'classifier for books; book'
assert gloss(['a; ' + 'b' * 70 + '; c', 'd'], '') == 'a; d'

# ── 목록 읽기 ────────────────────────────────────────────────────────
LEVELS = {'一级': '1', '二级': '2', '三级': '3', '四级': '4', '五级': '5', '六级': '6', '七-九级': '7-9'}
rows = list(csv.DictReader(open(VOCAB, encoding='utf-8-sig')))
assert len(rows) == 11000, len(rows)
items, todo, stat = collections.defaultdict(list), [], collections.Counter()
used = collections.defaultdict(set)    # (낱말, 병음) → 앞 번호(称1)가 이미 쓴 뜻 — 称2 는 나머지 뜻에서 고른다
for r in rows:
    lv = LEVELS[r['级别'].split('（')[0]]                  # 「四级（五级）」 = 4급 낱말이 5급에서 다른 뜻으로 다시 나옴
    word = re.sub(r'\d+$', '', r['词语'])                  # 本1·本2 — 목록의 동형어 번호
    pos = r['词性'].replace('（', '').replace('）', '')
    hit, how = lookup(word, r['拼音'].split('/'))
    raw = [d for e in hit for d in e[2]]
    defs = clean(raw)
    if hit and not defs:
        defs, how = resolve_ref(raw), 'ref'
    if not defs:
        stat[how if not hit else 'nodef'] += 1
        todo.append((word, r['拼音'], lv, r['词性'], how if not hit else 'nodef'))
        continue
    stat[how] += 1
    trad = list(dict.fromkeys(e[0] + ('兒' if word.endswith('儿') and not e[0].endswith('兒') else '') for e in hit))   # 口哨儿 → 본꼴 口哨 로 찾았으면 兒 를 되붙인다
    tip = []
    if trad != [word]: tip.append('Traditional: ' + ' / '.join(trad))     # 간체 꼴을 그대로 쓰는 항목도 있으면 함께 적는다(里 / 裏 / 裡)
    cl = classifiers(raw)
    if cl: tip.append('Measure word: ' + ', '.join(cl[:3]))
    key = (word, r['拼音'])
    en = gloss([d for d in defs if d not in used[key]] or defs, pos)
    used[key].update(d for d in defs if d in en)
    items[lv].append({'w': word, 'ipa': r['拼音'], 'en': en, 'tip': ' · '.join(tip), 'how': how})

# ── 묶음: 병음 첫 성모 — 작으면 다음 성모와 합친다 ──────────────────────
INITIALS = ['a', 'b', 'c', 'ch', 'd', 'e', 'f', 'g', 'h', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r',
            's', 'sh', 't', 'w', 'x', 'y', 'z', 'zh']
def initial(p):
    s = toneless(norm(p)).replace('ü', 'u')
    return s[:2] if s[:2] in ('ch', 'sh', 'zh') else s[:1]

def groups(ws):
    """[(제목, [낱말])]. 한 묶음은 적어도 전체의 1/20(최소 10), 합치다 그 두 배를 넘게 되면 거기서 끊는다"""
    by = collections.defaultdict(list)
    for x in sorted(ws, key=lambda x: (toneless(norm(x['ipa'])), norm(x['ipa']), x['w'])):
        by[initial(x['ipa'])].append(x)
    assert set(by) <= set(INITIALS), set(by) - set(INITIALS)
    least, out, keys, cur = max(10, len(ws) // 20), [], [], []
    for k in INITIALS:
        if k not in by: continue
        if cur and len(cur) + len(by[k]) > 2 * least: out.append((keys, cur)); keys, cur = [], []
        keys.append(k); cur += by[k]
        if len(cur) >= least: out.append((keys, cur)); keys, cur = [], []
    if cur:
        if out: out[-1] = (out[-1][0] + keys, out[-1][1] + cur)
        else: out.append((keys, cur))
    return [('·'.join(k.capitalize() for k in ks), xs) for ks, xs in out]

assert initial('zhōngguó') == 'zh' and initial('Ōuzhōu') == 'o' and initial('lǜ') == 'l'
assert [t for t, _ in groups([{'w': c, 'ipa': p} for c, p in
        [('爱', 'ài')] * 3 + [('八', 'bā')] * 12 + [('吃', 'chī')] * 10 + [('中', 'zhōng')] * 2])] == ['A·B', 'Ch·Zh']

# ── 팩 쓰기 ──────────────────────────────────────────────────────────
LICENSE = 'CC BY-SA 4.0'
SOURCE = ('낱말 목록: HSK 3.0 시험 대강(2025) 어휘 — ofou/hsk 词汇.csv(MIT, 공식 조회 시스템 정리본). '
          '영어 뜻·정자·양사: CC-CEDICT(CC BY-SA 4.0), 목록과 간체·병음이 같은 항목. '
          '이 팩은 위 자료를 가공한 것으로 CC BY-SA 4.0 을 따른다.')
NATIVE = {'1': '一级', '2': '二级', '3': '三级', '4': '四级', '5': '五级', '6': '六级', '7-9': '七—九级'}
KR = lambda lv: f'{lv}급'
EN = lambda lv: f'Level {lv}' if lv != '7-9' else 'Levels 7–9'

index_path = os.path.join(OUTDIR, 'index.json')
index = json.load(open(index_path, encoding='utf-8'))
for lv in LEVELS.values():
    ws = items[lv]
    levels = []
    for i, (title, xs) in enumerate(groups(ws), 1):
        words = [{'w': x['w'], 'ipa': x['ipa'], 'm': {'en': x['en']}, **({'tip': {'en': x['tip']}} if x['tip'] else {})}
                 for x in xs]
        levels.append({'level': i, 'title': {'kr': title, 'en': title},
                       'sub': {'kr': f'{len(xs)}단어', 'en': f'{len(xs)} words'}, 'words': words})
    pid = f'hsk-{lv}'
    pack = {'id': pid, 'target': 'zh', 'extra': True, 'dictionary': True,
            'menuLabel': {'kr': f'HSK {KR(lv)}', 'en': f'HSK {lv}'},
            'name': {'kr': f'HSK {KR(lv)} 단어 사전', 'en': f'HSK {EN(lv)} Vocabulary'},
            'nativeName': f'HSK {NATIVE[lv]}', 'flag': '🇨🇳', 'tts': 'zh-CN',
            'desc': {'kr': f'HSK {KR(lv)} 어휘 {len(ws)}단어 — 병음 순', 'en': f'{len(ws):,} HSK {lv} words in pinyin order'},
            'source': SOURCE, 'license': LICENSE,            # 엔진은 읽지 않는다 — 출처 표기용
            'specialChars': [], 'columnLabels': {'ipa': {'kr': '병음', 'en': 'Pinyin'}},
            'columnOrder': ['word', 'ipa', 'meaning', 'speak'], 'levels': levels}
    text = json.dumps(pack, ensure_ascii=False, separators=(',', ':'))
    path = os.path.join(OUTDIR, f'{pid}.json')
    open(path, 'w', encoding='utf-8', newline='\n').write(text)
    doc = {'id': pid, 'file': f'{pid}.json', 'name': pack['name'], 'flag': '🇨🇳', 'target': 'zh',
           'desc': {'kr': (f'HSK 3.0 {KR(lv)} 어휘(2025 시험 대강)를 병음 순으로 모은 열람용 사전. 병음·영어 뜻·정자·양사가 붙어 있습니다. '
                           f'한국어 뜻은 아직 없어, 열면 설명 언어가 English 로 바뀝니다. 낱말 목록은 ofou/hsk, 영어 뜻은 CC-CEDICT. {LICENSE}.'),
                    'en': (f'A browse-only Chinese–English dictionary of the HSK 3.0 {EN(lv)} vocabulary (2025 syllabus) in pinyin order, '
                           f'with pinyin, traditional forms and measure words. Word list: ofou/hsk. English glosses: CC-CEDICT. {LICENSE}.')}}
    i = next((k for k, d in enumerate(index['docs']) if d['id'] == pid), None)
    if i is not None: index['docs'][i] = doc
    else:                                                        # 처음이면 중국어 단어장 뒤에, 급 순서대로
        last = max((k for k, d in enumerate(index['docs']) if d.get('target') == 'zh'), default=len(index['docs']) - 1)
        index['docs'].insert(last + 1, doc)
    how = collections.Counter(x['how'] for x in ws)
    print(f'→ {os.path.normpath(path)}  {len(ws)}단어 {round(len(text.encode()) / 1024)} KB  묶음 {len(levels)}  '
          + ' '.join(f'{k}{v}' for k, v in how.items()))

json.dump(index, open(index_path, 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
print('맞춤:', dict(stat), ' 못 실음', len(todo))
if TODO:
    with open(TODO, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 간체\t목록 병음\t급\t품사\t까닭(none = CEDICT 에 없음 · ambiguous = 읽기를 못 가름 · nodef = 뜻이 참조뿐)\n')
        for t in todo: f.write('\t'.join(t) + '\n')
