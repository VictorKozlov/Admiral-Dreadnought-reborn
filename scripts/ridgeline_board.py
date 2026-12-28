"""Operate the existing Admiral project through Ridgeline's model and Admiral's revisioned API."""
from argparse import ArgumentParser
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
import json
from ridgeline.model import validate


def portable_description(task):
    text='\n\n'.join(filter(None,(task['description'],task['deliverable'],task['gate'],task['note'])))
    units=len(text.encode('utf-16-le'))//2
    if units>10000:
        raise ValueError(f"{task['id']} exceeds the Ridgeline description limit by {units-10000} "
                         "UTF-16 units. Preserve the earlier entries in a project document "
                         "and keep a summary with its location on the card.")
    return text


def project(doc):
    groups={e['id']:i for i,e in enumerate(doc['epics'],1)}
    numbers={t['id']:i for i,t in enumerate(doc['tasks'],1)}
    epics=[dict(id=groups[e['id']],name=e['name'],description=e['goal']+'\n'+e['gate'],color=i%6)
           for i,e in enumerate(doc['epics'])]
    cards=[]
    for t in doc['tasks']:
        cards.append(dict(id=numbers[t['id']],title=t['id']+' · '+t['title'],description=portable_description(t),
             status=t['status'],priority={'P0':'Urgent','P1':'High','P2':'Medium','P3':'Low'}[t['priority']],
             assignee=t['assignee'],due='',epic=groups[t['epic']],labels=[t['id'],t['owner'],t['scope']],
             checklist=[dict(text=k,done=v) for k,v in zip(t['criteria'],t['checks'],strict=True)],
             requires=[numbers[k] for k in t['requires']]))
    result=dict(format="ridgeline/1",name="Admiral Dreadnoughts",tasks=cards,epics=epics,
                nextTask=len(cards)+1,nextEpic=len(epics)+1)
    validate(result)
    return result

def api(route='board',rev=None,data=None):
    opts={} if data is None else dict(method='PATCH',headers={'Content-Type':'application/json','If-Match':str(rev)},
                                     data=json.dumps(data).encode())
    req=Request('http://127.0.0.1:8774/api/'+route,**opts)
    with build_opener(ProxyHandler({})).open(req,timeout=10) as response:return json.load(response)

def update(key,status,note=None,checks=False,expected=None):
    state=api()
    if state['schema']!='dreadnoughts-board' or (expected is not None and state['revision']!=expected):
        raise ValueError("Wrong board or unexpected revision")
    # Apply replacement notes in memory first. This also lets users repair
    # an oversized historical entry through the adapter.
    task=next(t for t in state['board']['tasks'] if t['id']==key)
    if note is not None:
        task['note']=note
    board=project(state['board'])
    card=next(t for t in board['tasks'] if t['labels'][0]==key)
    card['status']=status
    if checks:
        for step in card['checklist']:step['done']=True
    validate(board)
    patch=dict(status=card['status'],checks=[step['done'] for step in card['checklist']])
    if note is not None:patch['note']=note
    revision=api("tasks/"+key,state['revision'],patch)['revision']
    saved=api()
    if saved['revision']!=revision:raise ValueError('Board changed during update')
    check=project(saved['board'])
    got=next(t for t in check['tasks'] if t['labels'][0]==key)
    if (got['status']!=status or got['checklist']!=card['checklist']
            or got['description']!=card['description']):raise ValueError('Task readback differs')
    return revision

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path)
    p.add_argument('--task')
    p.add_argument('--status')
    p.add_argument('--note')
    p.add_argument('--checks-complete',action='store_true')
    p.add_argument('--revision',type=int)
    a=p.parse_args()
    if a.task:
        if not a.status or a.revision is None:p.error('Supply status and revision for an update')
        update(a.task,a.status,a.note,a.checks_complete,a.revision)
    state=api()
    board=project(state['board'])
    print(board['name'],board['format'],state['revision'],len(board['tasks']),'tasks',
          sum(len(t['requires']) for t in board['tasks']),'links')
    if a.out:
        with a.out.open('x',encoding='utf8') as out:out.write(validate(board))
    else:
        for task in board['tasks']:
            if task['status']=='In progress':print(task['title'])
