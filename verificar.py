"""Verifica los CSV de medir.py por un cálculo independiente, sin conexiones."""
from collections import Counter, defaultdict
from pathlib import Path
from math import ceil, isfinite
import csv, sys

def read(path):
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))

def check(cond, error):
    if not cond: raise ValueError(error)

def main(path):
    requests,summary = read(path/'peticiones.csv'),read(path/'resumen.csv')
    groups = defaultdict(list)
    ids=set()
    for r in requests:
        ident = (r['caso'],r['repeticion'],r['id'])
        check(ident not in ids, f'ID repetido {ident}')
        ids.add(ident)
        check(r['http'] in ('200','502','503'),str(ident))
        check(isfinite(float(r['ms'])) and float(r['ms'])>=0,str(ident))
        groups[r['caso']].append(r)
    check(len(summary)==len(groups)==5 and set(groups)=={x['caso'] for x in summary},'Faltan condiciones')
    for s in summary:
        case = s['caso']
        g=groups[case]
        histogram=Counter(r['http'] for r in g)
        ok=[r for r in g if r['http']=='200']
        dest=Counter(r['destino'] for r in ok)
        lat=sorted(float(r['ms']) for r in ok)
        check(set(dest)<= {'private','public'},case)
        for key,val in {'n':len(g),'privada':dest['private'],'publica':dest['public'],
                        'h200':histogram['200'],'h503':histogram['503'],'h502':histogram['502'],
                        'a_tiempo':sum(t<=1000 for t in lat)}.items():
            check(int(s[key])==val, f'{case}: {key} no coincide')
        if lat:
            check(float(s['p95_ms'])==lat[ceil(95*len(lat)/100)-1],case+' p95')
        elif s['p95_ms']: raise ValueError(case+' p95 sin respuestas 200')
        print(case, 'OK',len(g),'peticiones,',s['a_tiempo'],'a tiempo')
    print(f'Total verificado: {len(requests)} peticiones en cinco condiciones.')
if __name__=='__main__':
    main(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent/'evidencias')
