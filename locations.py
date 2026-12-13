"""Parse the CLI's ISO, country, city and optional ping columns."""
import re
import unicodedata

FASTEST='Fastest available'


def valid(value):
    return (isinstance(value,str) and 1<=len(value)<=63 and value[0].isalpha()
            and all(c.isalnum() or c in " .,'()-’" for c in value))


def search_key(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',value.casefold())
                   if not unicodedata.combining(c))


def parse(text):
    rows={}
    for raw in re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',text).splitlines():
        fields=re.split(r'\s*[|│]\s*|\t+| {2,}',raw.strip(' │|\t'))
        if len(fields)<3:
            continue
        code,country,city=(v.strip() for v in fields[:3])
        if not re.fullmatch('[A-Z]{2}',code) or not valid(city) or not valid(country):
            continue
        ping=''
        if len(fields)>3:
            match=re.fullmatch(r'(\d{1,6}(?:\.\d+)?)\s*(?:ms)?',fields[3].strip(),re.I)
            if match:
                ping=match[1]+' ms'
        rows[(code,city.casefold())]=[city.title() if city.isupper() else city,
                                      country.title() if country.isupper() else country,code,ping]
    if not rows:
        raise ValueError('No readable locations. Check sign-in and refresh when disconnected.')
    return ordered(rows.values())


def ordered(rows):
    """Sort fresh and previously cached estimates identically."""
    def key(row):
        match=re.fullmatch(r'(\d{1,6}(?:\.\d+)?) ms',row[3])
        return (float(match[1]) if match else float('inf'),row[0].casefold(),row[2])
    return sorted(rows,key=key)
