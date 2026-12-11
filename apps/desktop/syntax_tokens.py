"""Lightweight lexical colors for incomplete C++/Python code, without executing it."""
import builtins
import keyword
import re

CPP_KEYWORDS = set('alignas alignof asm auto break case catch class const constexpr consteval constinit continue co_await co_return co_yield decltype default delete do else enum explicit export extern false for friend goto if inline mutable namespace new noexcept nullptr operator private protected public register reinterpret_cast requires return sizeof static static_assert static_cast struct switch template this thread_local throw true try typedef typeid typename union using virtual volatile while dynamic_cast const_cast and or not xor bitand bitor compl and_eq or_eq xor_eq not_eq'.split())
CPP_TYPES = set('bool char char8_t char16_t char32_t wchar_t double float int long short signed unsigned void size_t ptrdiff_t int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t string wstring string_view vector array deque list forward_list map unordered_map multimap unordered_multimap set unordered_set multiset unordered_multiset pair tuple queue priority_queue stack bitset optional variant any span unique_ptr shared_ptr weak_ptr nullptr_t exception'.split())
CPP_BUILTINS = set('cin cout cerr clog wcin wcout endl ends flush move forward min max swap sort stable_sort lower_bound upper_bound binary_search equal_range distance advance begin end rbegin rend accumulate iota gcd lcm abs labs llabs sqrt pow log exp sin cos tan floor ceil round trunc printf scanf puts getline getchar putchar malloc calloc realloc free memcpy memset strlen strcmp strcpy assert make_pair make_tuple make_unique make_shared'.split())
PY_TYPES = {name for name in dir(builtins) if isinstance(getattr(builtins, name), type)}
PY_BUILTINS = set(dir(builtins)) - PY_TYPES
PY_KEYWORDS = set(keyword.kwlist) | {'match', 'case'}
AFTER_IDENTIFIER = re.compile(r'\s*(::|\()')
NUMBER = r"(?<![\w.])(?:0[xX][0-9a-fA-F_']+(?:\.[0-9a-fA-F_']*)?(?:[pP][+-]?\d+)?|0[bB][01_']+|0[oO][0-7_]+|(?:\d[\d_']*(?:\.[\d_']*)?|\.\d[\d_']*)(?:[eE][+-]?\d[\d_']*)?)[uUlLfFjJ]*"
TOKEN = re.compile(rf"(?P<number>{NUMBER})|(?P<identifier>[^\W\d]\w*)|(?P<bracket>[()\[\]{{}}])|(?P<operator>(?:->\*|<=>|\*\*|//|<<|>>|==|!=|<=|>=|:=|->|&&|\|\||\+\+|--|[-+*/%=&|^~!<>?:@])=?)", re.UNICODE)
CPP_START = re.compile(r'//|/\*|(?:u8|u|U|L)?R"([^\s()\\"]{0,16})\(|(?:u8|u|U|L)?["\']')
PY_START = re.compile(r'''\#|(?i:br|rb|fr|rf|r|u|b|f)?(?:\x27\x27\x27|"""|\x27|")''')


def quoted_end(text, start, delimiter):
    position = start
    while position < len(text):
        if text.startswith(delimiter, position): return position + len(delimiter)
        position += 2 if text[position] == '\\' else 1
    return -1


def syntax_spans(text, language, previous=''):
    """Return code-point [start,end,token] ranges and the continuation state."""
    python = language == 'python'
    spans, position, state = [], 0, previous
    starter = PY_START if python else CPP_START
    while position < len(text):
        start = position
        if state:
            if state == 'comment':
                end = text.find('*/', position)
                end = end + 2 if end >= 0 else -1
                token = 'comment'
            elif state.startswith('raw:'):
                delimiter = ')' + state[4:] + '"'
                end = text.find(delimiter, position)
                end = end + len(delimiter) if end >= 0 else -1
                token = 'string'
            else:
                end = quoted_end(text, position, state.split(':', 1)[1])
                token = 'string'
        else:
            match = starter.search(text, position)
            if match is None: break
            start = match.start()
            opening = match.group()
            # C++ digit separators are part of a number, not a character literal.
            if (not python and opening == "'" and start+1 < len(text) and text[start+1].isalnum()
                    and start > 0 and (text[start-1].isalnum() or text[start-1] == '_')):
                position = match.end()
                continue
            if opening == '#' or opening == '//':
                spans.append((start, len(text), 'comment'))
                break
            if opening == '/*':
                state = 'comment'
                end = text.find('*/', match.end())
                end = end + 2 if end >= 0 else -1
                token = 'comment'
            elif not python and 'R"' in opening:
                state = 'raw:' + match.group(1)
                delimiter = ')' + match.group(1) + '"'
                end = text.find(delimiter, match.end())
                end = end + len(delimiter) if end >= 0 else -1
                token = 'string'
            else:
                delimiter = (opening[-3:] if opening.endswith(('"""', "'''")) else opening[-1])
                state = ('triple:' if len(delimiter) == 3 else 'quote:') + delimiter
                end = quoted_end(text, match.end(), delimiter)
                token = 'string'
        if end < 0:
            spans.append((start, len(text), token))
            if state.startswith('quote:') and (len(text) - len(text.rstrip('\\'))) % 2 == 0:
                state = ''
            position = len(text)
            break
        spans.append((start, end, token))
        position, state = end, ''

    # Protect strings/comments before recognizing words, calls and punctuation.
    code = list(text)
    for start, end, _ in spans: code[start:end] = ' ' * (end-start)
    code = ''.join(code)
    special = []
    if python:
        decorator = re.match(r'^\s*(@[^\W\d][\w.]*)', code)
        if decorator: special.append((*decorator.span(1), 'decorator'))
        imported = re.match(r'^\s*from\s+([\w.]+)', code)
        if imported: special.append((*imported.span(1), 'namespace'))
        imported = re.match(r'^\s*import\s+(.+)', code)
        if imported:
            for match in re.finditer(r'(?:^|,)\s*([\w.]+)', imported.group(1)):
                a, b = match.span(1)
                special.append((imported.start(1)+a, imported.start(1)+b, 'namespace'))
    else:
        directive = re.match(r'^\s*(#\s*[A-Za-z_]\w*)', code)
        if directive: special.append((*directive.span(1), 'preprocessor'))
        included = re.match(r'^\s*#\s*include\s*(<[^>]+>)', code)
        if included: special.append((*included.span(1), 'string'))
        macro = re.match(r'^\s*#\s*(?:define|undef)\s+([A-Za-z_]\w*)', code)
        if macro: special.append((*macro.span(1), 'constant'))
        for match in re.finditer(r'\bnamespace\s+([A-Za-z_]\w*(?:::\w+)*)', code):
            special.append((*match.span(1), 'namespace'))
    for start, end, _ in special: code = code[:start] + ' '*(end-start) + code[end:]
    declared = {}
    for match in re.finditer(r'\b(class|struct|enum|typename|def)\s+(?:class\s+|struct\s+)?([^\W\d]\w*)', code):
        declared[match.start(2)] = 'function' if match.group(1) == 'def' else 'type'
    for match in re.finditer(r'\busing\s+([^\W\d]\w*)\s*=', code): declared[match.start(1)] = 'type'
    words = PY_KEYWORDS if python else CPP_KEYWORDS
    for match in TOKEN.finditer(code):
        token = match.lastgroup
        value = match.group()
        if token == 'identifier':
            suffix = AFTER_IDENTIFIER.match(code, match.end())
            after = suffix.group(1) if suffix else ''
            if match.start() in declared: token = declared[match.start()]
            elif value in (('True', 'False', 'None', 'Ellipsis', 'NotImplemented') if python else ('true', 'false', 'nullptr')):
                token = 'constant'
            elif value in words: token = 'keyword'
            elif value in (PY_TYPES if python else CPP_TYPES): token = 'type'
            elif value.isupper() and any(c.isalpha() for c in value): token = 'constant'
            elif not python and after.startswith('::'): token = 'namespace'
            elif value in (PY_BUILTINS if python else CPP_BUILTINS): token = 'builtin'
            elif value[0].isupper(): token = 'type'
            elif after.startswith('('): token = 'function'
            else: token = 'variable'
        spans.append((match.start(), match.end(), token))
    return spans + special, state
