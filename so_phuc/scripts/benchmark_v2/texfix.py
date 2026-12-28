# -*- coding: utf-8 -*-
"""Rút gọn cách trình bày một số công thức của v1 khi đưa sang v2 (giá trị không đổi).

  \\dfrac{1}{\\dfrac{a}{b}}          -> \\dfrac{b}{a}          (D51)
  \\dfrac{1}{1}                      -> 1                      (D51)
  \\dfrac{\\dfrac{a}{b}}{z}          -> \\dfrac{a}{bz}         (D37)
  \\dfrac{[-]\\dfrac{a}{b}+iz}{1+z}  -> \\dfrac{[-]a+biz}{b(1+z)}  (D44)
  \\sqrt{- x + y + c}               -> \\sqrt{c + y - x}      (căn bắt đầu bằng số hạng âm: đưa số hạng dương lên trước)
  a(z_1+z_2)z_3=bz_1z_2              -> chia hai vế cho thừa số chung của a, b (D54), ví dụ 8:-6 -> 4:-3,
                                        4√3:√3 -> 4:1, 17/3:-14/3 -> 17:-14; không quy đồng khi số bị phình to

Mỗi lần thay đều được kiểm tra bằng SymPy: biểu thức cũ và mới phải bằng nhau.
"""
import re
from fractions import Fraction
import sympy as sp

Z = sp.Symbol('z')


# ------------------------------------------------------------------ TeX -> SymPy (chỉ đủ cho các mảnh được thay)
def _tex_to_sympy(t):
    s = t.replace('\\left', '').replace('\\right', '').replace(' ', '')
    for _ in range(20):
        n = re.sub(r'\\dfrac\{([^{}]*)\}\{([^{}]*)\}', r'((\1)/(\2))', s)
        n = re.sub(r'\\sqrt\{([^{}]*)\}', r'sqrt(\1)', n)
        n = re.sub(r'\^\{([^{}]*)\}', r'**(\1)', n)
        n = re.sub(r'\^(\d)', r'**\1', n)
        if n == s: break
        s = n
    s = re.sub(r'(?<=[0-9)])(?=[a-z(])', '*', s)        # 3sqrt, 2(, )(, 5iz
    s = re.sub(r'(?<=[iz])(?=[a-z0-9(])', '*', s)       # iz, z(
    s = re.sub(r'\bi\b', 'I', s.replace('*i*', '*I*'))
    s = s.replace('i*', 'I*').replace('*i', '*I')
    s = re.sub(r'(?<![a-zA-Z])i(?![a-zA-Z])', 'I', s)
    return sp.sympify(s, locals={'z': Z, 'I': sp.I, 'sqrt': sp.sqrt})


def _same(old, new):
    a, b = _tex_to_sympy(old), _tex_to_sympy(new)
    for zv in (sp.Rational(3, 7) + sp.Rational(2, 5) * sp.I, sp.Rational(-5, 3) + 2 * sp.I):
        if abs(complex(sp.N((a - b).subs(Z, zv), 30))) > 1e-20:
            return False
    return True


def _checked(old, new):
    if not _same(old, new):
        raise ValueError('texfix: không bằng nhau: %s  ->  %s' % (old, new))
    return new


# ------------------------------------------------------------------ các phép thay
FR = r'\\dfrac\{(\d+)\}\{(\d+)\}'

def _recip(m):                     # \dfrac{1}{\dfrac{a}{b}}
    a, b = int(m.group(1)), int(m.group(2))
    f = Fraction(b, a)
    new = str(f.numerator) if f.denominator == 1 else '\\dfrac{%d}{%d}' % (f.numerator, f.denominator)
    return _checked(m.group(0), new)

def _over_z(m):                    # \dfrac{\dfrac{a}{b}}{z}
    return _checked(m.group(0), '\\dfrac{%s}{%sz}' % (m.group(1), m.group(2)))

def _d44(m):                       # \dfrac{[-]\dfrac{a}{b}+iz}{1+z}
    sign = '-' if m.group(1) else ''
    a, b = m.group(2), m.group(3)
    return _checked(m.group(0), '\\dfrac{%s%s+%siz}{%s(1+z)}' % (sign, a, b, b))

def _split_terms(r):
    """Tách tổng ở mức ngoài cùng thành [(dấu, số hạng)]."""
    terms, depth, cur, sign = [], 0, '', '+'
    s = r.strip()
    if s.startswith('-'): sign, s = '-', s[1:].strip()
    i = 0
    while i < len(s):
        ch = s[i]
        if ch in '{(': depth += 1
        elif ch in '})': depth -= 1
        if depth == 0 and ch in '+-' and cur.strip() and s[i - 1] == ' ':
            terms.append((sign, cur.strip())); sign, cur = ch, ''
        else:
            cur += ch
        i += 1
    terms.append((sign, cur.strip()))
    return terms

def _sqrt_neg(whole, inner):       # \sqrt{...}: hằng số trước, rồi số hạng dương, cuối cùng số hạng âm
    terms = _split_terms(inner)
    if len(terms) < 2: return whole
    pos = [t for s, t in terms if s == '+']
    neg = [t for s, t in terms if s == '-']
    if not pos: return whole
    const = [t for t in pos if '\\sqrt' not in t]
    other = [t for t in pos if '\\sqrt' in t]
    body = ' + '.join(const + other) + ''.join(' - ' + t for t in neg)
    new = '\\sqrt{%s}' % body
    if new.replace(' ', '') == whole.replace(' ', ''): return whole
    return _checked(whole, new)

def _z_over(m):                    # \dfrac{z}{z±\dfrac{a}{b}} -> \dfrac{bz}{bz±a}   (D35)
    sign, a, b = m.group(1), m.group(2), m.group(3)
    return _checked(m.group(0), '\\dfrac{%sz}{%sz%s%s}' % (b, b, sign, a))

def _rationalize(m):               # \dfrac{1}{k \sqrt{n}} -> \dfrac{\sqrt{n}}{kn}   (D51)
    k = int(m.group(1)) if m.group(1) else 1
    n = int(m.group(2))
    return _checked(m.group(0), '\\dfrac{\\sqrt{%d}}{%d}' % (n, k * n))

def _inner_braces(s, start):
    """Trả về vị trí kết thúc của nhóm {...} bắt đầu tại s[start] == '{'."""
    depth = 0
    for k in range(start, len(s)):
        if s[k] == '{': depth += 1
        elif s[k] == '}':
            depth -= 1
            if depth == 0: return k
    raise ValueError('ngoặc lệch: ' + s)

def _fix_sqrt_neg(t):
    out, i = '', 0
    while True:
        j = t.find('\\sqrt{', i)
        if j < 0: return out + t[i:]
        k = _inner_braces(t, j + 5)
        out += t[i:j] + _sqrt_neg(t[j:k + 1], t[j + 6:k])
        i = k + 1


COEF = re.compile(r'^(-)? ?(?:(\d+)|\\dfrac\{(\d+)\}\{(\d+)\})? ?(?:\\sqrt\{(\d+)\})?$')

def _coef(s):
    """Hệ số dạng [-][n | \\dfrac{p}{q}][\\sqrt{k}] -> (số hữu tỉ, k)."""
    m = COEF.match(s.strip())
    if not m: return None
    sign = -1 if m.group(1) else 1
    if m.group(2): r = Fraction(int(m.group(2)))
    elif m.group(3): r = Fraction(int(m.group(3)), int(m.group(4)))
    else: r = Fraction(1)
    return sign * r, int(m.group(5)) if m.group(5) else 1

def _fmt(r, k, left):
    n = abs(r.numerator); s = '-' if r < 0 else ''
    assert r.denominator == 1
    rad = '\\sqrt{%d}' % k if k != 1 else ''
    if rad:
        body = rad if n == 1 else '%d %s' % (n, rad)
        return ('- ' if s else '') + body
    if n == 1: return s
    return s + str(n)

def _d54(m):                       # a(z_1+z_2)z_3=bz_1z_2 -> chia hai vế cho thừa số chung
    a, b = _coef(m.group(1)), _coef(m.group(2))
    if a is None or b is None: return m.group(0)
    (ra, ka), (rb, kb) = a, b
    from math import gcd, lcm
    gk = gcd(ka, kb)
    same_rad = gk > 1
    ka, kb = ka // gk, kb // gk                    # căn chung (√10 và √5 có chung √5): rút gọn căn
    L = lcm(ra.denominator, rb.denominator)
    ia, ib = ra * L, rb * L
    g = gcd(ia.numerator, ib.numerator)
    ia, ib = ia / g, ib / g
    # chỉ rút gọn khi thật sự có thừa số chung (số không phình to, ví dụ 16/3 và -3/5 giữ nguyên)
    if max(abs(ia), abs(ib)) > max(abs(ra.numerator), abs(rb.numerator)) and not same_rad:
        return m.group(0)
    new ='%s(z_1+z_2)z_3=%sz_1z_2' % (_fmt(ia, ka, True), _fmt(ib, kb, False))
    old = '%s(z_1+z_2)z_3=%sz_1z_2' % (m.group(1), m.group(2))
    if new.replace(' ', '') == old.replace(' ', ''): return m.group(0)
    # kiểm tra: tỉ số hai hệ số không đổi
    def v(s):
        s = s.strip()
        return sp.Integer(1) if s == '' else sp.Integer(-1) if s == '-' else _tex_to_sympy(s)
    na, nb = new.split('(z_1+z_2)z_3=')[0], new.split('=')[1][:-len('z_1z_2')]
    if sp.simplify(v(m.group(1)) * v(nb) - v(m.group(2)) * v(na)) != 0:
        raise ValueError('texfix D54: tỉ số đổi: %s -> %s' % (old, new))
    return new

def fix(tex):
    """Áp dụng cho một công thức $...$ (có hoặc không có dấu $).

    Chỉ sửa cách viết thật sự có vấn đề: phân số lồng phân số và chia cho 1.
    Các biểu thức dài, thứ tự số hạng, mẫu chứa căn, thừa số chung... giữ nguyên như v1
    (biểu thức phức tạp cũng là một thách thức cần đánh giá).
    """
    t = tex
    t = re.sub(r'\\dfrac\{1\}\{' + FR + r'\}', _recip, t)
    t = re.sub(r'\\dfrac\{' + FR + r'\}\{z\}', _over_z, t)
    t = re.sub(r'\\dfrac\{(- ?)?' + FR + r'\+iz\}\{1\+z\}', _d44, t)
    t = re.sub(r'(?<![\d}])\\dfrac\{(\d+)\}\{1\}', lambda m: _checked(m.group(0), m.group(1)), t)
    t = re.sub(r'\\dfrac\{z\}\{z([+-])\\dfrac\{(\d+)\}\{(\d+)\}\}', _z_over, t)
    return t


def _order_sum(expr):
    """Sắp tổng ở mức ngoài cùng: hằng số trước, rồi số hạng dương, cuối cùng số hạng âm."""
    terms = _split_terms(expr)
    if len(terms) < 2: return expr
    pos = [t for s, t in terms if s == '+']
    neg = [t for s, t in terms if s == '-']
    if not pos: return expr
    const = [t for t in pos if '\\sqrt' not in t and '\\left' not in t]
    other = [t for t in pos if t not in const]
    body = ' + '.join(const + other) + ''.join(' - ' + t for t in neg)
    if body.replace(' ', '') == expr.replace(' ', ''): return expr
    return _checked(expr, body)

def fix_option(tex):
    """Một công thức trong phương án: rút gọn như fix(), rồi sắp tổng ngoài cùng của giá trị."""
    return fix(tex)   # phương án giữ nguyên cách viết của v1, chỉ sửa lỗi giống phần đề

MATH = re.compile(r'\$[^$]+\$')
def fix_text(s, option=False):
    """Áp dụng cho mọi công thức trong một đoạn văn bản (option=True cho phần phương án)."""
    f = fix_option if option else fix
    return MATH.sub(lambda m: f(m.group(0)), s)
