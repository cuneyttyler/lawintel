import httpx, json
B='http://127.0.0.1:5001/api/v1'
c=httpx.Client(timeout=120)
def search(q, dt='decision', page=1):
    r=c.get(f'{B}/documents/search-stream/', params={'q':q,'doc_type':dt,'page':page})
    return r.status_code, r.text[:160].replace('\n',' ')
print('src', c.get(f'{B}/sources/').status_code)
for i in range(11):
    s,t=search(f'kira sozlesmesi {i}')
    print(i+1, s, t[:110])
print('page2 of search 11 (not charged separately):', search('kira sozlesmesi 3', page=2)[0])
print('mevzuat first:', search('kira', 'legislation')[0])
r=c.post(f'{B}/chat/sessions/', json={}); print('session', r.status_code, r.text[:100])
sid=r.json()['id']
for i in range(4):
    r=c.post(f'{B}/chat/sessions/{sid}/ask_stream/', json={'question':'kira artisi ne kadar olabilir'})
    print('chat',i+1, r.status_code, r.text[:140].replace('\n',' '))
print('summary', c.post(f'{B}/documents/00000000-0000-0000-0000-000000000000/summary/').text[:150])
