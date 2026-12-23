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


def favourites(values):
    """Keep only country and city identifiers, independent of ping and row order."""
    if not isinstance(values,list):
        return set()
    return {v for v in values if isinstance(v,str) and re.fullmatch('[A-Z]{2}:.*',v)
            and valid(v[3:])}


def ranked(rows,stars):
    # A stable partition preserves the existing latency order within each group.
    return sorted(rows,key=lambda row: favourite_id(row[0],row[2]) not in stars) if stars else rows


def ambiguous(city,rows):
    # The CLI accepts a city but cannot disambiguate by country.
    return len({code for name,_,code,_ in rows if name.casefold()==city.casefold()})>1


def favourite_id(city,code):
    return code+':'+city.casefold()
