"""Deterministic prop parsing and local player resolution; no language-model API."""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re
import unicodedata

ALIASES={
 'pra':['points rebounds assists','pts reb ast','pra'],
 'pr':['points rebounds','points and rebounds','pts rebs','p r','pr'],
 'pa':['points assists','points and assists','pts ast','p a','pa'],
 'ra':['rebounds assists','rebounds and assists','reb ast','r a','ra'],
 'fga':['field goal attempts','fga'], 'fgm':['field goals made','field goals','fgm'],
 'threes':['three pointers','three pointer','3 pointers','3pm','threes'],
 'turnovers':['turnovers','turnover','tov','to'],
 'points':['points','point','pts'], 'rebounds':['rebounds','rebound','rebs','reb'],
 'assists':['assists','assist','ast']}
UNSUPPORTED=['blocks','steals','double double','triple double','dunks']
NICKNAMES={'steph':'stephen','joker':'nikola jokic','jokic':'jokic','lebron':'lebron'}


def normalize(value):
    value=unicodedata.normalize('NFKD',value).encode('ascii','ignore').decode().lower()
    value=value.replace('+',' ').replace('-',' ')
    return re.sub(r'\s+',' ',re.sub(r"[^a-z0-9. ]",' ',value)).strip()


@dataclass
class ParsedQuery:
    name: str
    prop: str
    line: float


def parse_query(text):
    if re.search(r'(?<!\w)-\d',text):raise ValueError('The line must be nonnegative.')
    text=normalize(text)
    for stat in UNSUPPORTED:
        if re.search(r'\b'+stat+r'\b',text): raise ValueError(f'{stat.title()} is not supported in this prototype.')
    choices=sorted(((alias,prop) for prop,aliases in ALIASES.items() for alias in aliases),key=lambda x:len(x[0]),reverse=True)
    match=None
    for alias,prop in choices:
        found=re.search(r'\b'+re.escape(alias)+r'\b',text)
        if found:
            match=(prop,found);break
    if match is None: raise ValueError('Specify a prop, e.g. Curry points 28.5 or Jokic rebounds 12.5.')
    prop,found=match;text=text[:found.start()]+' '+text[found.end():]
    lines=re.findall(r'(?<![a-z0-9])\d+(?:\.\d+)?(?![a-z0-9])',text)
    if len(lines)!=1: raise ValueError('Provide one numeric line, e.g. points 28.5.')
    line=float(lines[0])
    if not 0<=line<=200: raise ValueError('The line must be between 0 and 200.')
    text=re.sub(r'(?<![a-z0-9])\d+(?:\.\d+)?(?![a-z0-9])',' ',text)
    filler={'yo','what','are','the','odds','gets','get','over','under','or','tonight','today','tomorrow','should','i','take','about','how','will','score','scores','please','of','for','is','s','and'}
    words=[w for w in text.split() if w not in filler]
    name=' '.join(NICKNAMES.get(w,w) for w in words)
    return ParsedQuery(name,prop,line)


def resolve_player(name,players,previous_id=None):
    if not name:
        if previous_id is None: raise ValueError('Which player? Start with a name, e.g. Stephen Curry points 28.5.')
        matches=[p for p in players if p['player_id']==previous_id]
    else:
        norm=normalize(name);tokens=norm.split()
        exact=[p for p in players if normalize(p['player_name'])==norm]
        matches=exact or [p for p in players if all(t in normalize(p['player_name']).split() for t in tokens)]
        if not matches:
            scored=sorted([(max(SequenceMatcher(None,norm,normalize(p['player_name'])).ratio(),
                             SequenceMatcher(None,norm,normalize(p['player_name']).split()[-1]).ratio()),p) for p in players],key=lambda x:x[0],reverse=True)
            matches=[p for score,p in scored if score>=.82 and score>=scored[0][0]-.08]
    unique={p['player_id']:p for p in matches}
    if not unique: raise ValueError('Player not found. Try the full name; run python run_daily.py to refresh rosters.')
    if len(unique)>1: raise ValueError('Ambiguous player: '+', '.join(p['player_name'] for p in unique.values())+'. Use the full name.')
    return next(iter(unique.values()))
