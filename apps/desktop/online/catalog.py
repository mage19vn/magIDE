"""Trusted local catalogue. Submission routes are discovered from the actual problem page."""
from dataclasses import dataclass
import ipaddress
from urllib.parse import urlsplit

@dataclass(frozen=True)
class OnlineProblem:
    id:str='dzero27'
    title:str='DZERO27'
    url:str='https://oj.uniedu.vn/problem/dzero27'
    provider:str='UniEdu'
    io_hint:str='Theo đề online: DZERO27.INP → DZERO27.OUT'

DZERO27=OnlineProblem()

def origin(url):
    try:
        value=urlsplit(url)
        if value.username is not None or value.password is not None or not value.hostname:return ''
        port=value.port
        if value.scheme not in('http','https'):return ''
        return value.scheme+'://'+value.hostname.lower()+((':'+str(port))if port and port!=(443 if value.scheme=='https'else 80)else'')
    except ValueError:return ''

def allowed_page(url,problem=DZERO27):
    return bool(origin(url))and origin(url)==origin(problem.url)

def safe_external(url):
    if not origin(url)or urlsplit(url).scheme!='https':return False
    host=urlsplit(url).hostname.lower()
    if host=='localhost'or host.endswith(('.localhost','.local')):return False
    try:return ipaddress.ip_address(host).is_global
    except ValueError:return True

def submission_link(links,problem=DZERO27):
    for item in links if isinstance(links,list)else[]:
        if not isinstance(item,dict):continue
        label=' '.join(str(item.get('text','')).split()).casefold();url=item.get('url','')
        if label in('nộp bài','nộp lời giải','submit','submit solution')and allowed_page(url,problem)and problem.id.casefold()in urlsplit(url).path.casefold()and urlsplit(url).path!=urlsplit(problem.url).path:
            return url
    return None
