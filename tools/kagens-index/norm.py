# -*- coding: utf-8 -*-
# Must mirror KageNS.kt norm(searchName(name)) exactly, so index keys match the plugin's lookups.
import re
_tashkeel = re.compile(r'[ً-ْٰ]')
_year = re.compile(r'\b(19|20)\d{2}\b')
_season = re.compile(r'(?:الموسم|موسم|season|part)\s*[0-9٠-٩]*', re.I)
_seasonAr = re.compile(r'(?:ال)?(?:موسم|جزء)\s*(?:الاول|الاولى|الثاني|الثانيه|الثالث|الثالثه|الرابع|الرابعه|الخامس|الخامسه|السادس|السادسه|السابع|السابعه|الثامن|الثامنه|التاسع|التاسعه|العاشر|[0-9٠-٩]+)?')
_sNum = re.compile(r'\bs\d+\b', re.I)
_type = re.compile(r'(مترجم|مدبلج|فيلم|مسلسل|انمي|كامل|complete|the complete)', re.I)
_noise = re.compile(r'(فيلم|مسلسل|انمي|برنامج|مشاهده|تحميل|مترجم|مدبلج|كامل|اون ?لاين|الحلقه|حلقه|جزء|the )')
_nonword = re.compile(r'[^0-9A-Za-z؀-ۿ]+')

def _alef(s):
    for a,b in (('أ','ا'),('إ','ا'),('آ','ا'),('ى','ي'),('ة','ه'),('ؤ','و'),('ئ','ي')):
        s=s.replace(a,b)
    return s

def search_name(s):  # KageNS.searchName
    s=_alef(s)
    s=_year.sub(' ',s); s=_season.sub(' ',s); s=_seasonAr.sub(' ',s); s=_sNum.sub(' ',s); s=_type.sub(' ',s)
    return re.sub(r'\s+',' ',s).strip()

def norm(s):  # KageNS.norm
    s=s.lower(); s=_tashkeel.sub('',s); s=_alef(s)
    s=_year.sub(' ',s); s=_season.sub(' ',s); s=_noise.sub(' ',s)
    s=_nonword.sub(' ',s)
    return re.sub(r'\s+',' ',s).strip()

def key(name, series, anime):
    return norm(search_name(name))+'|'+('s' if series else 'm')+'|'+('a' if anime else 'x')
