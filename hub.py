"""Hub de Aprovações: página local (http://localhost:4747) onde a pessoa comenta análises grandes com pinos, e a conversa recebe só o texto.

  python hub.py publicar --pasta "PASTA NO CLAUDE" --chat "TÍTULO DA CONVERSA NO CLAUDE" --titulo "Página inicial: três opções de título" --mensagem mensagem.md pagina.html [imagem.jpg ...]
        --mensagem: tudo o que você escreveria no chat sobre a entrega. Aparece no topo do item, com campo para a pessoa responder. Sem ela, não publica. No chat, só o link e uma linha.
        mesmo título no mesmo chat = versão nova, só quando a peça mudou. Pergunta da pessoa se responde com responder, ou em item novo só com isso. Devolve o id do bloco. Visual pronto: copiar modelo.html e trocar o conteúdo.
        No HTML, data-ref="Linha > Coluna" em cada trecho: é o que diz à conversa onde está o comentário.
        Caixinha para aprovar: data-grupo="Produto" data-op="OPÇÃO" no elemento (uma por grupo; data-rec na recomendada). A página põe a classe "on" na
        marcada. Elemento com data-todos marca todas as recomendadas. As escolhas chegam junto do "geral".
        nomes: pasta e conversa iguais aos da barra lateral do Claude da pessoa; o título diz o que ela vai ver ou decidir. Fora disso, não publica e explica.
  python hub.py nomear --chat "NOME DE HOJE" --nome "TÍTULO NO CLAUDE" --pasta "PASTA NO CLAUDE"   a conversa mudou de nome ou de lugar: muda só o que aparece
  python hub.py esperar --chat "NOME DA CONVERSA"   rodar em segundo plano: termina quando a pessoa aperta "Enviar", com os comentários de todos os blocos
  python hub.py ler --chat "..." [--tudo]           o que ainda não foi lido
  python hub.py responder ID "1=feito, troquei" "geral=ok"
        desenho: a pessoa também risca o layout. Chega como "desenho N [onde] imagem.png": abrir a imagem para ver o que foi marcado; a da página inteira, só se precisar. Responder com "desenho=..."
  python hub.py pedir-ok ID [ID ...]                a versão no ar espera o ok da pessoa, mesmo sem escolha em aberto (ou publicar --pede-ok)
  python hub.py consulta ID [ID ...]                bloco que já foi superado: vai para o fim, como "Só consulta"
  python hub.py apagar ID [ID ...]                  tira o bloco da página (vai para dados/.lixo)
  python hub.py servir                              só a página
  python hub.py atualizar                           instala a versão nova. O hub só avisa que ela existe, nunca troca sozinho
"""
import sys,os,json,re,time,socket,math,html,html.parser,shutil,argparse,subprocess,threading,unicodedata,mimetypes,urllib.parse as up,urllib.request as ur,zipfile,io,tempfile
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
AQUI=os.path.dirname(os.path.abspath(__file__)); DADOS=os.path.join(AQUI,'dados'); PORTA=int(os.environ.get('HUB_PORTA') or 4747); URL=f'http://localhost:{PORTA}'
os.makedirs(DADOS,exist_ok=True); mimetypes.add_type('text/css','.css'); mimetypes.add_type('font/woff2','.woff2')
REPO='blueflag-company/hub-de-aprovacoes'
agora=lambda:time.strftime('%Y-%m-%d %H:%M')
slug=lambda t:re.sub(r'[^a-z0-9]+','-',unicodedata.normalize('NFKD',t).encode('ascii','ignore').decode().lower()).strip('-')[:60]
class Trava:
    def __enter__(s):
        s.c=os.path.join(DADOS,'.trava')
        for _ in range(200):
            try: os.close(os.open(s.c,os.O_CREAT|os.O_EXCL)); return
            except (FileExistsError,PermissionError):
                try:
                    if time.time()-os.path.getmtime(s.c)>10: os.remove(s.c)
                except OSError: pass
                time.sleep(.05)
        raise RuntimeError('dados ocupados')
    def __exit__(s,*a): os.remove(s.c)
arq=lambda i:os.path.join(DADOS,i,'bloco.json')
def le(i):
    if not re.fullmatch(r'[a-z0-9-]+(__[a-z0-9-]+)?',i) or not os.path.exists(arq(i)): raise KeyError(i)
    return json.load(open(arq(i),encoding='utf8'))
def grava(b):
    b.update(b.pop('_antes',{})); t=arq(b['id'])+'.tmp'; json.dump(b,open(t,'w',encoding='utf8'),ensure_ascii=False,indent=1); os.replace(t,arq(b['id']))
def nomes():
    """dados/.nomes.json: {id da conversa: {nome, pasta, sessao, junto}}. O nome e a pasta que a pessoa vê no Claude, sem mexer nos itens."""
    try: n=json.load(open(os.path.join(DADOS,'.nomes.json'),encoding='utf8')); return n if isinstance(n,dict) else {}
    except (OSError,ValueError): return {}
def guarda_nomes(N): t=os.path.join(DADOS,'.nomes.json'); json.dump(N,open(t+'.tmp','w',encoding='utf8'),ensure_ascii=False,indent=1); os.replace(t+'.tmp',t)
def cid(c,N=None):
    """O id da conversa: vale o nome de hoje e os de antes."""
    N=nomes() if N is None else N; c=slug(c)
    c=c if c in N else next((k for k,x in N.items() if x.get('nome') and slug(x['nome'])==c and not x.get('junto')),c)
    return N.get(c,{}).get('junto') or c
def veste(b,N=None):
    """Troca só o que aparece. Os nomes gravados no item voltam na hora de gravar."""
    N=nomes() if N is None else N; c=cid(b['chat_id'],N); x=N.get(c,{}); novo=dict(chat=x.get('nome') or b['chat'],pasta=x.get('pasta') or b['pasta'],chat_id=c)
    a={k:b[k] for k,v in novo.items() if b[k]!=v}
    if a: b['_antes']=a; b.update(novo)
    return b
def todos():
    r=[]; N=nomes()
    for i in os.listdir(DADOS):
        if os.path.exists(arq(i)): r.append(veste(le(i),N))
    return sorted(r,key=lambda b:b['versoes'][-1].get('c',0),reverse=True)  # c = quando a versão nasceu; refazer só o visual não muda
def do_chat(c): c=cid(c); return [b for b in todos() if b['chat_id']==c]
def falta_enviar(b): return bool(b.get('veredito')) or any(x.get('novo') for x in b['itens']+b['geral']) or any(x['estado']=='rascunho' for x in b['itens']+b.get('desenho',[])) or bool((b.get('rascunho','')+b.get('rascunho_msg','')).strip()) or b.get('marcas',{})!=b.get('marcas_env',{})
def na_tela(i):
    try: return time.time()-os.path.getmtime(os.path.join(DADOS,'.aberto-'+i))<12
    except OSError: return False
def opcoes(i,n):
    """{(grupo, opção)} das caixinhas de uma versão."""
    o=set()
    class P(html.parser.HTMLParser):
        def handle_starttag(s,t,a):
            a=dict(a)
            if a.get('data-grupo') and a.get('data-op'): o.add((a['data-grupo'],a['data-op']))
    P().feed(open(os.path.join(DADOS,i,f'v{n}','index.html'),encoding='utf8').read()); return o
def comentadas(b):
    """Perguntas da versão no ar que a pessoa respondeu por escrito, com um comentário em cima delas, em vez de marcar a caixinha."""
    v=b['versoes'][-1]; onde={}; G=set(); SOLTAS={'area','base','br','col','embed','hr','img','input','link','meta','source','track','wbr'}
    class P(html.parser.HTMLParser):
        pilha=[]
        def handle_starttag(s,t,a):
            a=dict(a); perto=a.get('data-ref') or(s.pilha[-1][1] if s.pilha else '')
            if a.get('data-grupo') and a.get('data-op'): G.add(a['data-grupo']); perto and onde.setdefault(perto,set()).add(a['data-grupo'])
            if t not in SOLTAS: s.pilha.append((t,perto))
        def handle_startendtag(s,t,a): s.handle_starttag(t,a); t in SOLTAS or s.pilha.pop()
        def handle_endtag(s,t):
            k=next((k for k in range(len(s.pilha)-1,-1,-1) if s.pilha[k][0]==t),None)
            if k is not None: del s.pilha[k:]
    P.pilha=[]; P().feed(open(os.path.join(DADOS,b['id'],f'v{v["n"]}','index.html'),encoding='utf8').read()); r=set()
    for x in b['itens']:
        if x.get('v')!=v['n'] or x['estado']=='rascunho': continue
        f=re.sub(r'^perto de ','',x.get('ref') or ''); r|={g for g in G if f==g or f.startswith(g+' > ')}
        if len(onde.get(f,()))==1: r|=onde[f]
    return r
MIN_CONTEXTO=120
def sem_contexto(s,pular=()):
    """{pergunta: o que falta}. Quem responde não leu a conversa: cada pergunta traz texto que a explica e a prova do que ela fala, em imagem ou link."""
    SOLTAS={'area','base','br','col','embed','hr','img','input','link','meta','source','track','wbr'}
    raiz=dict(t='',pai=None,f=[],g=set(),op=False,prova=False,so=False,txt=''); G={}
    class P(html.parser.HTMLParser):
        no=raiz
        def handle_starttag(z,t,a):
            a=dict(a); pai=z.no; x=dict(t=t,pai=pai,f=[],g=set(),so=pai['so'] or 'data-so-texto' in a,op=pai['op'] or bool(a.get('data-grupo') and a.get('data-op')),prova=t in('img','svg','video','picture') or(t=='a' and bool(re.match('https?://',a.get('href') or ''))),txt=''); pai['f'].append(x)
            if a.get('data-grupo') and a.get('data-op'):
                G.setdefault(a['data-grupo'],[]).append(x); y=x
                while y: y['g'].add(a['data-grupo']); y=y['pai']
            if t not in SOLTAS: z.no=x
        def handle_startendtag(z,t,a):
            z.handle_starttag(t,a)
            if t not in SOLTAS: z.no=z.no['pai']
        def handle_endtag(z,t):
            y=z.no
            while y and y['t']!=t: y=y['pai']
            if y and y['pai']: z.no=y['pai']
        def handle_data(z,d):
            if not z.no['op'] and z.no['t'] not in('style','script','title','svg'): z.no['txt']+=d
    P().feed(s); r={}
    def soma(x,g):
        """Texto e prova dentro de x, sem entrar no espaço de outra pergunta."""
        t,v=x['txt'],x['prova']
        for f in x['f']:
            if f['g'] and g not in f['g']: continue
            a,b=soma(f,g); t+=' '+a; v=v or b
        return t,v
    for g,ops in G.items():
        if g in pular: continue
        x=ops[0]
        while x['pai'] and(len(G)==1 or(x['t']!='section' and x['pai']['t'] not in('','html','body','main'))): x=x['pai']  # uma pergunta só: vale o que estiver em qualquer parte da página
        t,v=soma(x,g); n=len(' '.join(t.split())); f=[]
        if n<MIN_CONTEXTO: f.append(f'só {n} caracteres de explicação')
        if not v and not ops[0]['so']: f.append('sem print nem link')
        if f: r[g]=' e '.join(f)
    return r
def proprio(t): return re.split(r'(?:^|\n)(?:Marcados: |O que não foi comentado: )',t,maxsplit=1)[0]  # texto complementar sem as linhas que o hub acrescenta
def reenvia(b):
    """O que a pessoa corrigiu depois de enviado. Se a conversa ainda não tinha lido, só troca; se já leu, chega como correção."""
    for x in b['itens']:
        t=x.pop('novo',None)
        if not t: continue
        if x['estado']!='enviado': x['antes']=x['texto']; x.pop('resposta',None)
        x.update(texto=t,estado='enviado')
    for x in list(b['geral']):
        t=x.pop('novo',None)
        if not t: continue
        if x['estado']=='enviado': x['texto']=t+x['texto'][len(proprio(x['texto'])):]
        else: b['geral'].append(dict(v=x['v'],texto=t,antes=proprio(x['texto']),em=agora(),estado='enviado',**({'msg':True} if x.get('msg') else {}))); x['trocado']=True
def corrigido(x): return f"CORREÇÃO, vale só este texto: {x['texto']} (substitui: \"{x['antes']}\")" if x.get('antes') else x['texto']
RESTO=' > O que não comentei'  # marca do fim de cada seção: "está ok" ou "não está ok"
def recusou(v): return v.get('resp')=='reprovado' or bool(v.get('resto_nao'))
def ja_ok(v):
    """A pessoa já aprovou esta versão, ou disse que o que não comentou está ok. Não se pede de novo."""
    return v.get('resp')!='reprovado' and(v.get('resp')=='aprovado' or bool(v.get('resto_ok')))
def resolveu(b,so_marcas=False):
    """A pessoa enviou a resposta desta versão e não ficou nada em aberto: aprovou, disse que o resto está ok ou respondeu todas as perguntas.
    Comentário em cima da pergunta também é resposta. so_marcas: conta só as caixinhas, para a conversa poder pedir a escolha de propósito."""
    v=b['versoes'][-1]; O={g for g,_ in opcoes(b['id'],v['n'])}; C=set() if so_marcas or not v.get('env') else comentadas(b)
    return bool(v.get('env')) and not recusou(v) and v.get('resp')!='observacao' and not O-set(b.get('marcas',{}))-C and(ja_ok(v) or bool(O&set(b.get('marcas',{}))))
def sem_marcar(b): return sorted({g for g,_ in opcoes(b['id'],b['versoes'][-1]['n'])}-set(b.get('marcas',{})))
def do_resto(m):
    """O que a pessoa disse do que não comentou, em uma linha para a conversa."""
    onde=lambda ok:'; '.join(k[:-len(RESTO)] for k,v in m.items() if k.endswith(RESTO) and (v=='está ok')==ok)
    return '. '.join(t+x for t,x in(('está OK em: ',onde(True)),('NÃO está ok em: ',onde(False))) if x)
def texto_de(i,n): return ' '.join(html.unescape(re.sub(r'<[^>]*>',' ',open(os.path.join(DADOS,i,f'v{n}','index.html'),encoding='utf8').read())).split())
def sem_decisao(b):
    """Na versão no ar não falta escolha e a conversa não pediu ok: é só novidade para ver, não cobra a pessoa."""
    V=b['versoes']; v=V[-1]
    if len(V)>1 and not v.get('resp') and recusou(V[-2]): return False  # a anterior foi reprovada: esta precisa de resposta
    return(not v.get('pede') or ja_ok(v) or resolveu(b)) and not {g for g,_ in opcoes(b['id'],v['n'])}-set(b.get('marcas',{}))-(comentadas(b) if v.get('env') else set())
AVISO_VER='SEM AVISO: a pessoa já respondeu e não há escolha em aberto, então a versão entrou no item como "Claude atualizou", sem notificar. Se você só respondeu a uma pergunta, ela não vai achar a resposta aqui: use responder, ou um item novo só com isso. A mensagem do item conta o que mudou; no chat, mande o link e uma linha. Se você precisa do ok dela: python hub.py pedir-ok '
AVISO_NOV='NOVIDADE: não há escolha em aberto, então aparece como "Novidade para ver" e não cobra a pessoa. Se você precisa do ok dela: python hub.py pedir-ok '
def entra(b,guarda_marcas):
    """Põe no ar a versão que estava guardada. O que a pessoa marcou e não enviou continua, se a opção ainda existir."""
    v=b.pop('espera'); m={}
    if guarda_marcas:
        ops=opcoes(b['id'],v['n'])
        novas={g:o for g,o in b.get('marcas',{}).items() if b.get('marcas_env',{}).get(g)!=o}; T=texto_de(b['id'],v['n'])
        m={g:o for g,o in novas.items() if (g,o) in ops or(g.endswith(RESTO) and(g.startswith('Item inteiro') or g[:-len(RESTO)] in T))}
        sumiu=do_resto({g:o for g,o in novas.items() if g.endswith(RESTO) and g not in m})  # a seção mudou de nome ou saiu: vira texto, para não se perder
        if sumiu: b['rascunho']=(b.get('rascunho','').rstrip()+f"\nNa v{b['versoes'][-1]['n']}, o que não comentei {sumiu}").strip()
    b['versoes'].append(v); b['marcas']=m; b['marcas_env']={}; b.pop('antes',None)
escuta=lambda chat_id:os.path.join(DADOS,'.escuta-'+chat_id)
def ouvindo(chat_id):
    try: return time.time()-os.path.getmtime(escuta(chat_id))<15
    except OSError: return False

def iguais(i,a,b):
    """As duas versões mostram exatamente a mesma coisa."""
    p=lambda n:os.path.join(DADOS,i,f'v{n}')
    if not os.path.isdir(p(a)): return False
    L=sorted(os.listdir(p(a)))
    return L==sorted(os.listdir(p(b))) and all(open(os.path.join(p(a),f),'rb').read()==open(os.path.join(p(b),f),'rb').read() for f in L)
def nao_lido(b): return b['estado']=='enviado' or any(x['estado']=='enviado' for x in partes(b))
NAO_LI='a pessoa enviou algo em {} que você ainda não leu. Leia primeiro: python hub.py ler --chat "{}"'
def sem_resposta(b):
    """Comentário que a conversa leu e ainda não respondeu: [(como chamar no responder, texto)]."""
    o=[(str(x['n']),x['texto']) for x in b['itens'] if x['estado']=='lido']
    g=[proprio(x['texto']).strip() for x in b['geral'] if x['estado']=='lido' and not x.get('trocado')]
    if any(g): o.append(('geral',' / '.join(t for t in g if t)))
    if any(x['estado']=='lido' for x in b.get('desenho',[])): o.append(('desenho','a pessoa riscou o layout'))
    return o
def lembra(chat):
    """A pessoa pode ter enviado algo que a conversa não leu, ou enviar depois que a conversa parou de esperar."""
    L=[b['titulo'] for b in do_chat(chat) if nao_lido(b)]
    if L: print(f'AVISO: há resposta da pessoa que você ainda não leu em: {" / ".join(L)}. Antes de seguir, rode: python hub.py ler --chat "{chat}"')
    elif not ouvindo(cid(chat)): print(f'AVISO: esta conversa não está esperando. A pessoa ainda pode comentar, e você não ficaria sabendo. Deixe em segundo plano: python hub.py esperar --chat "{chat}"')

# ---------- conversa ----------
def no_app():
    """O aplicativo do Board está instalado neste computador, com Aprovações ligada? Então a pessoa vê o hub por lá."""
    try:
        with open(os.path.join(os.environ['APPDATA'],'company.blueflag.board','configuracoes.json'),encoding='utf-8-sig') as f: return PORTA==4747 and json.load(f).get('hub') is True
    except(OSError,KeyError,ValueError,AttributeError): return False
IR={}
def abre_app(): os.startfile('company.blueflag.board://abrir?l=%2Faprovacoes')  # endereço fixo: o item não vai nele, fica só na memória do hub
def abrir(q):
    """Mostra um item no aplicativo do Board. A página do hub que está dentro dele pergunta de tempos em tempos e vai sozinha para o item."""
    i=str(q.get('id') or ''); tem=no_app()
    if tem and re.fullmatch(r'[a-z0-9-]+__[a-z0-9-]+',i) and os.path.exists(arq(i)): IR.update(id=i,chat=veste(le(i))['chat_id'],em=time.time())
    elif tem: IR.clear()
    if tem:
        try: abre_app()
        except OSError: IR.clear(); tem=False
    return dict(app=tem)
FECHADO=' Dúvida ou decisão que ainda falta vai em um item novo: outro --titulo, só com ela e com o contexto, sem repetir o que a pessoa já aprovou ou resolveu no chat. Versão com os ajustes pedidos entra aqui sem caixinhas e sem --pede-ok. Só se a peça foi refeita e ela precisa aprovar tudo de novo: repita com --mesmo-item.'
MIN_MENSAGEM=80
SEM_MENSAGEM='NÃO PUBLIQUEI: falta a mensagem para a pessoa. Ela lê no hub, não no chat, e o que fica só no chat se perde. Mande --mensagem com o texto, ou o arquivo .md com ele: tudo o que você escreveria no chat sobre esta entrega (o que fez, o que mudou, o que decidiu sozinho, o que falta e o que precisa dela). No chat, só o link e uma linha.'
def mensagem(t):
    """O texto, ou o arquivo com ele."""
    if t and os.path.isfile(t): t=open(t,encoding='utf-8-sig').read()
    return (t or '').strip()[:20000]
# ---------- nomes: a pessoa procura no hub pelo mesmo nome que vê no Claude ----------
COMO_NOMEAR='''
Como nomear:
- --pasta: o nome da pasta ou do projeto em que esta conversa aparece na barra lateral do Claude da pessoa, igual ao que está lá. Nunca o assunto da entrega. Se há níveis, separe com " / ".
- --chat: o título desta conversa no Claude, igual ao que está lá. Um só para tudo o que você publicar.
- --titulo: o que a pessoa vai ver ou decidir, para quem lê só a lista meses depois: a peça ou o lugar + o que é. "Página de baixar o aplicativo: layout novo", e não "Layout" ou "Ajustes".
Para saber os dois primeiros no aplicativo do Claude: ferramenta get_session com "self" (title e o último nome de cwd). Sem ela, pergunte à pessoa.'''
partes_pasta=lambda t:[p.strip() for p in t.split('/') if p.strip()]
sessao=lambda:os.environ.get('CLAUDE_CODE_HOST_SESSION_ID') or os.environ.get('CLAUDE_CODE_SESSION_ID') or ''
VAGAS=set('a o as os e de da do das dos em no na nos nas com para por um uma novo nova novos novas item itens peca pecas layout layouts ajuste ajustes opcao opcoes copy texto textos versao final duvida duvidas aprovar aprovacao entrega analise revisao proposta propostas pagina paginas tela telas arte artes'.split())
def confere_nomes(a,chat,ja_tem):
    N=nomes(); x=N.get(chat,{}); s=sessao(); erro=''
    com={b['chat_id'] for b in todos()}  # conversa sem item nenhum não prende nome
    dono=next((k for k,v in N.items() if s and v.get('sessao')==s and not v.get('junto') and k in com),None)
    if dono and dono!=chat: erro=f'esta conversa já publica no hub como "{N[dono]["nome"]}", na pasta "{" / ".join(N[dono]["pasta"])}". Use esse mesmo --chat para qualquer assunto; o assunto vai no --titulo. Se o título da conversa mudou no Claude: python hub.py nomear --chat "{N[dono]["nome"]}" --nome "TÍTULO NOVO"'
    elif chat in com and x.get('sessao') and s and x['sessao']!=s: erro=f'"{a.chat}" é o nome de outra conversa. Use o título desta. Se você assumiu o lugar dela: python hub.py nomear --chat "{a.chat}" --sessao {s}'
    elif chat in com and x.get('pasta') and [slug(p) for p in x['pasta']]!=[slug(p) for p in partes_pasta(a.pasta)]: erro=f'a pasta desta conversa é "{" / ".join(x["pasta"])}", e não "{a.pasta}". Se ela mudou de lugar no Claude: python hub.py nomear --chat "{a.chat}" --pasta "PASTA NOVA"'
    elif not partes_pasta(a.pasta) or not chat: erro='falta o nome da pasta ou da conversa.'
    elif not ja_tem:
        W=re.sub(r'^[\d\W]+','',a.titulo).split(); fora=VAGAS|set(slug(a.chat+' '+a.pasta).split('-'))
        if len(W)<3 or not [w for w in slug(' '.join(W)).split('-') if w not in fora]: erro=f'o título "{a.titulo}" não diz o que é para ver ou decidir.'
    if erro: sys.exit('NÃO PUBLIQUEI: '+erro+COMO_NOMEAR)
def registra_nomes(a,chat):
    N=nomes(); x=N.get(chat,{})
    if x.get('sessao','')!=sessao() and sum(b['chat_id']==chat for b in todos())<2: x={}  # nome que sobrou de uma conversa já apagada
    N[chat]=x
    x.setdefault('nome',a.chat); x.setdefault('pasta',partes_pasta(a.pasta))
    if sessao() and chat not in('teste','exemplo'): x.setdefault('sessao',sessao())
    guarda_nomes(N)
def nomear(a):
    """Muda só o nome e a pasta que aparecem. Itens, comentários e links continuam os mesmos."""
    with Trava():
        N=nomes(); c=cid(a.chat,N); B=[b for b in todos() if b['chat_id']==c]
        if not B: sys.exit(f'não existe a conversa "{a.chat}"')
        if a.junto:
            j=cid(a.junto,N)
            if j==c or not any(b['chat_id']==j for b in todos()): sys.exit(f'não existe outra conversa "{a.junto}"')
            for v in N.values():
                if v.get('junto')==c: v['junto']=j
            N[c]=dict(junto=j); guarda_nomes(N); return print(f'{c}: os itens agora aparecem em {j}')
        if a.nome and cid(a.nome,N)!=c and any(b['chat_id']==cid(a.nome,N) for b in todos()): sys.exit(f'já existe uma conversa "{a.nome}". Se é a mesma, use --junto "{a.nome}"')
        x=N.setdefault(c,{}); x['nome']=a.nome or x.get('nome') or B[0]['chat']; x['pasta']=partes_pasta(a.pasta or '') or x.get('pasta') or B[0]['pasta']
        if a.sessao: x['sessao']=a.sessao
        guarda_nomes(N); print(f'{c}: "{x["nome"]}", na pasta "{" / ".join(x["pasta"])}"')
def publicar(a):
    msg=mensagem(a.mensagem)
    chat=cid(a.chat); ja_tem=[b['id'] for b in do_chat(a.chat) if slug(b['titulo'])==slug(a.titulo)]; i=ja_tem[0] if ja_tem else f'{chat}__{slug(a.titulo)}'; confere_nomes(a,chat,bool(ja_tem)); d=os.path.join(DADOS,i); os.makedirs(d,exist_ok=True)
    with Trava():
        b=le(i) if os.path.exists(arq(i)) else dict(id=i,pasta=partes_pasta(a.pasta),chat=a.chat,chat_id=chat,titulo=a.titulo,versoes=[],itens=[],geral=[],rascunho='',prox=1)
        if b['versoes'] and nao_lido(b): sys.exit('NÃO PUBLIQUEI: '+NAO_LI.format(i,a.chat))
        troca_v=a.trocar and b['versoes'] and not any(x['v']==len(b['versoes']) for x in b['itens']+b.get('desenho',[]))
        S=[] if troca_v else sem_resposta(b)
        if S: sys.exit(f'NÃO PUBLIQUEI: há comentário sem resposta em {i}. Publicar a página inteira de novo faria a pessoa reler tudo para achar a resposta.\n'+'\n'.join(f'- {n}: {" ".join(t.split())[:160]}' for n,t in S)+f'\nResponda no próprio comentário: python hub.py responder {i} '+' '.join(f'"{n}=..."' for n,_ in S)+'\nSe era pergunta, ou se há algo novo para ela ver ou decidir, publique um item novo (outro --titulo) só com isso, sem repetir a página. Versão nova aqui, depois de responder, só se a peça mudou.')
        if len(msg)<MIN_MENSAGEM and(msg or not troca_v):
            if not b['versoes'] and not os.listdir(d): os.rmdir(d)
            sys.exit(SEM_MENSAGEM)
        n=len(b['versoes'])+(0 if troca_v else 1); v=os.path.join(d,f'v{n}'); nova=not os.path.exists(v); os.makedirs(v,exist_ok=True); usados={}
        def copia(o):
            if o not in usados: usados[o]=f'{len(usados)+1}{os.path.splitext(o)[1].lower()}'; shutil.copy(o,os.path.join(v,usados[o]))
            return usados[o]
        havia={g for g,_ in opcoes(i,n)} if troca_v else set()
        h=[x for x in a.arquivos if x.lower().endswith(('.html','.htm'))]
        if h:
            s=open(h[0],encoding='utf8').read(); base=os.path.dirname(os.path.abspath(h[0]))
            u=b['versoes'][-1] if b['versoes'] else {}
            if troca_v and not a.mesmo_item and(u.get('env') or u.get('versao')) and set(re.findall(r'data-grupo="([^"]*)"',s))-{html.escape(g) for g in havia}-havia: sys.exit(f'NÃO PUBLIQUEI: a pessoa já enviou a resposta de {i}, e a página tem pergunta nova.'+FECHADO)
            falta=sem_contexto(s,havia)
            if falta:
                if nova: shutil.rmtree(v)
                if not b['versoes'] and not os.listdir(d): os.rmdir(d)
                sys.exit('NÃO PUBLIQUEI: falta contexto para a pessoa conseguir responder.\n'+'\n'.join(f'- {g}: {x}' for g,x in falta.items())+'\nEla não lembra da conversa nem do que você escreveu no chat. Em cada pergunta, escreva o que é, onde aparece, como está hoje e o que muda com cada opção, e mostre: print da tela ou da peça, com o ponto marcado, ou link que abre direto no lugar (https; caminho de pasta não abre no hub). Se a decisão é só sobre um texto que já está inteiro na página, como opções de frase, ponha data-so-texto na seção dessa pergunta.')
            def troca(m):
                u=m[2]
                if re.match(r'(data|https?|#)',u): return m[0]
                c=up.unquote(re.sub(r'^file:///','',u)); c=c if os.path.isabs(c) else os.path.join(base,c)
                return m[1]+copia(c)+m[3] if os.path.exists(c) else m[0]
            s=re.sub(r'(\bsrc=")([^"]+)(")',troca,s); s=re.sub(r'(url\(["\']?)([^"\')]+)(["\']?\))',troca,s)
        else:
            s='<!doctype html><meta charset="utf8"><style>body{margin:0;background:#EBEBEB}img{display:block;width:100%;margin-bottom:16px}</style>'+''.join(f'<img data-ref="{os.path.splitext(os.path.basename(x))[0]}" src="{copia(os.path.abspath(x))}">' for x in a.arquivos)
        open(os.path.join(v,'index.html'),'w',encoding='utf8').write(s)
        if re.search(r'<script|(?:src="|url\(["\']?)https?://',s): print('AVISO: a página tem script ou imagem de internet, que não aparecem no hub. Salve a imagem ao lado do HTML e publique de novo com --trocar.')
        # atualização: a pessoa já respondeu a versão de antes e nesta não há nada a decidir, então não avisa. Se ela ainda devia resposta, continua devendo
        ant=b['versoes'][-1] if b['versoes'] else {}; ja=ant.get('nov') or(not troca_v and(ant.get('env') or b.get('estado') in('enviado','lido','consulta'))); ja=ja and(troca_v or not recusou(ant))
        if nova and not troca_v and ant and iguais(i,ant['n'],n):
            shutil.rmtree(v); sys.exit(f'NÃO PUBLIQUEI: a página é idêntica à v{ant["n"]} de {i}. Sem mudança, não há o que mostrar nem aprovar de novo.')
        if nova and not troca_v and not a.mesmo_item and not recusou(ant) and not b.get('espera') and((opcoes(i,n) and(ant.get('env') or ant.get('versao'))) or(ant.get('env') and resolveu(b,True) and a.pede_ok and not ant.get('resto_ok'))):
            shutil.rmtree(v); sys.exit(f'NÃO PUBLIQUEI: a pessoa já enviou a resposta de {i}, e item enviado fica fechado, mesmo com escolha sem marcar.'+FECHADO)
        ja_deu=a.pede_ok and not troca_v and bool(ant.get('resto_ok')) and not recusou(ant)  # disse que o resto está ok: a versão com os ajustes é novidade
        if ja_deu: a.pede_ok=False; print(f'AVISO: na v{ant["n"]} a pessoa disse que o que não comentou está ok, então esta versão entra sem pedir o ok de novo. Se mudou algo além do que ela comentou, diga isso a ela e rode: python hub.py pedir-ok {i}')
        extra=dict(pede=True) if a.pede_ok or(troca_v and ant.get('pede')) else {} if not ja or opcoes(i,n) else dict(nov=True) if troca_v else dict(versao=True)
        cobra=not troca_v and not extra.get('versao')
        if troca_v:  # refazer só o visual não muda o que a pessoa já respondeu; pergunta nova volta a esperar por ela
            extra.update({k:ant[k] for k in('env','resp','resto_ok','resto_nao') if k in ant})
            if {g for g,_ in opcoes(i,n)}<=havia: extra.update({k:ant[k] for k in('nov','visto','versao','retorno') if ant.get(k)})
            else: extra.pop('nov',None); extra.pop('env',None); cobra=True
        if msg or ant.get('msg') and troca_v: extra['msg']=msg or ant['msg']
        if not troca_v and b['versoes'] and (falta_enviar(b) or(b['estado']=='usuario' and na_tela(i))):  # nunca trocar a página embaixo de quem está respondendo
            b['espera']=dict(n=n,em=agora(),c=time.time(),t=int(time.time()),**extra); grava(b); guardou=True
        else: guardou=False
        if guardou: pass
        else:
          b.pop('espera',None)
          velha=b['versoes'][-1] if troca_v else {}; b['versoes'][n-1:]=[dict(n=n,em=velha.get('em',agora()),c=velha.get('c',time.time()),t=int(time.time()),**extra)]; b['estado']='usuario' if cobra else b['estado'] if troca_v else 'lido'
          if not troca_v: b['marcas']={}; b['marcas_env']={}; b.pop('antes',None)
          grava(b)
        registra_nomes(a,chat)
    garantir()
    if guardou: print(f'AVISO: a pessoa está respondendo a v{n-1}. A v{n} ficou guardada e entra quando ela enviar ou clicar em "Ver versão nova". Nada dela se perde: não publique de novo, só rode esperar.')
    elif extra.get('nov') and b['estado']=='usuario': print(AVISO_NOV+i)
    elif extra.get('versao') and not troca_v: print(AVISO_VER+i)
    lembra(a.chat); app=no_app()
    if app: print(f'O link abre o item no aplicativo do Board da pessoa (Aprovações, conversa "{a.chat}", item "{a.titulo}"). Mande este, e não o do navegador.')
    print(i,f'v{n}',f'{URL}/{"abrir" if app else ""}#{chat}/{i}')
VER={'aprovado':'APROVADO. Vale só para este item; os outros da conversa continuam esperando','reprovado':'REPROVADO. Não seguir com esta versão. O motivo está nos comentários; se não houver, pergunte no chat','observacao':'OBSERVAÇÃO. Não aprovou nem reprovou: leia o que a pessoa escreveu'}
partes=lambda b:b['itens']+b['geral']+b.get('desenho',[])
def quadros(b,T):
    """Junta traços vizinhos em quadros de até 1400 px de altura: [(y, altura, onde, H)]. A página tem 1800 px de largura."""
    H=max(x['h'] for x in T); g=[]
    for a,z,r in sorted((min(q[1] for q in x['p'])*H,max(q[1] for q in x['p'])*H,x.get('ref') or 'solto') for x in T):
        if g and a-g[-1][1]<200 and max(z,g[-1][1])-g[-1][0]<1100: g[-1][1]=max(z,g[-1][1]); r in g[-1][2] or g[-1][2].append(r)
        else: g.append([a,z,[r]])
    o=[]
    for a,z,r in g:
        h=min(H,max(700,int(z-a)+300)); y=int(max(0,min((a+z)/2-h/2,H-h))); o.append((y,h,r))
    return H,o
def navegador():
    for n in('chrome','google-chrome','chromium','msedge','microsoft-edge'):
        if shutil.which(n): return shutil.which(n)
    for r in[os.environ.get(k) for k in('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA')]:
        for c in('Google/Chrome/Application/chrome.exe','Microsoft/Edge/Application/msedge.exe'):
            if r and os.path.exists(os.path.join(r,c)): return os.path.join(r,c)
    for c in('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'):
        if os.path.exists(c): return c
def fotografa(F):
    """F = [(endereço, arquivo, altura)]. Fotografa o layout com o desenho por cima, com o navegador do computador, sem abrir janela."""
    if not F: return
    garantir(); n=navegador()
    def uma(f):
        u,a,h=f
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            try: subprocess.run([n,'--headless=new','--disable-gpu','--hide-scrollbars','--no-first-run','--force-device-scale-factor=0.6','--virtual-time-budget=5000',f'--user-data-dir={t}',f'--window-size=1800,{h}',f'--screenshot={a}',u],capture_output=True,timeout=40,creationflags=0x08000000 if os.name=='nt' else 0)
            except Exception: pass
        if not os.path.exists(a): print(f'AVISO: sem a imagem {os.path.basename(a)}. Abra no navegador: {u}')
    if not n: return [print('AVISO: sem Chrome ou Edge para gerar a imagem. Abra no navegador:',u) for u,_,_ in F]
    for i in range(0,len(F),3):
        L=[threading.Thread(target=uma,args=(f,)) for f in F[i:i+3]]; [x.start() for x in L]; [x.join() for x in L]
def novo_traco(x,V):
    """Confere e guarda um traço: livre (muitos pontos) ou forma de dois pontos (reta, seta, ret, elipse), com cor, espessura e marca-texto."""
    P=[[min(1,max(0,float(c))) for c in k[:2]] for k in x['p'][:4000]]; f=x.get('f') if x.get('f') in('reta','seta','ret','elipse') else 'livre'
    if not P or(f!='livre' and len(P)<2): raise ValueError('vazio')
    if f!='livre': P=[P[0],P[-1]]
    c=str(x.get('c') or ''); k=str(x.get('k') or '')
    return dict(v=min(V,max(1,int(x.get('v') or V))),k=k if re.fullmatch(r'[a-z0-9]{6,16}',k) else os.urandom(6).hex(),f=f,c=c.lower() if re.fullmatch(r'#[0-9a-fA-F]{6}',c) else '#1461ed',w=round(min(60,max(1,float(x.get('w') or 8))),1),m=bool(x.get('m')),p=P,h=max(100,min(60000,int(x['h']))),ref=str(x.get('ref',''))[:120],em=str(x.get('em') or agora())[:20],estado='rascunho')
def trilha(x,H):
    """O mesmo caminho que a página desenha (traco, no app.html)."""
    f=x.get('f','livre'); q=[(a*1800,b*H) for a,b in x['p']]; w=x.get('w',8)
    if f=='livre':
        if len(q)<3: return 'M'+'L'.join(f'{a:.1f} {b:.1f}' for a,b in q)+('l.1 0' if len(q)<2 else '')
        return f'M{q[0][0]:.1f} {q[0][1]:.1f}'+''.join(f'Q{q[i][0]:.1f} {q[i][1]:.1f} {(q[i][0]+q[i+1][0])/2:.1f} {(q[i][1]+q[i+1][1])/2:.1f}' for i in range(1,len(q)-1))+f'L{q[-1][0]:.1f} {q[-1][1]:.1f}'
    (a,b),(c,d)=q
    if f=='ret': return f'M{a:.1f} {b:.1f}H{c:.1f}V{d:.1f}H{a:.1f}Z'
    if f=='elipse': rx,ry,cy=abs(c-a)/2,abs(d-b)/2,(b+d)/2; e=min(a,c); return f'M{e:.1f} {cy:.1f}a{rx:.1f} {ry:.1f} 0 1 0 {2*rx:.1f} 0a{rx:.1f} {ry:.1f} 0 1 0 {-2*rx:.1f} 0Z'
    s=f'M{a:.1f} {b:.1f}L{c:.1f} {d:.1f}'
    if f=='seta':
        g=math.atan2(d-b,c-a); t=min(16+w*3,math.hypot(c-a,d-b)*.6); s+='M'+'L'.join(f'{px:.1f} {py:.1f}' for px,py in((c-t*math.cos(g-.5),d-t*math.sin(g-.5)),(c,d),(c-t*math.cos(g+.5),d-t*math.sin(g+.5))))
    return s
def contorno(c): return '#212833' if .299*int(c[1:3],16)+.587*int(c[3:5],16)+.114*int(c[5:7],16)>200 else '#fff'
def riscado(T,H):
    P=lambda x,c,w,o='':f'<path d="{trilha(x,H)}" stroke="{c}" stroke-width="{w}"{o}/>'
    cor=lambda x:x.get('c','#1461ed'); return ''.join(P(x,cor(x),x['w'],' opacity=".4"') for x in T if x.get('m'))+''.join(P(x,contorno(cor(x)),x.get('w',8)+7) for x in T if not x.get('m'))+''.join(P(x,cor(x),x.get('w',8)) for x in T if not x.get('m'))
def baixados():
    """A pasta Downloads da pessoa, mesmo quando ela mudou de lugar."""
    p=''
    if os.name=='nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k: p=os.path.expandvars(winreg.QueryValueEx(k,'{374DE290-123F-4565-9164-39C4925E467B}')[0])
        except OSError: pass
    return p if os.path.isdir(p) else os.path.join(os.path.expanduser('~'),'Downloads')
def papel(i):
    """O item inteiro numa página só (/papel/ID), do jeito que a pessoa vê: escolhas marcadas, desenhos, números e, no fim, os comentários. É o que vira PDF. Não leva as respostas da conversa."""
    b=le(i); v=len(b['versoes']); m=b.get('marcas',{}); e=lambda x:html.escape(str(x)); T=[x for x in b.get('desenho',[]) if x['v']==v]; H=max([x['h'] for x in T] or [2000])
    J=json.dumps(m).replace('<','\\u003c')
    I=sorted(b['itens'],key=lambda x:(-x['v'],x['n'])); txt=lambda x:x.get('novo') or x['texto']
    pinos=''.join(f'<a class="pin" href="http://nota.invalid/{x["n"]}" style="left:min({x["x"]*100:.3f}%,1750px);top:max({x["y"]*100:.4f}%,50px)">{x["n"]}</a>' for x in I if x['v']==v)
    L=[(x['n'],(f'Versão {x["v"]}. ' if x['v']!=v else '')+(x.get('ref') or 'Ponto solto'),txt(x)) for x in I]+[('',('' if x['v']==v else f'Versão {x["v"]}. ')+('Resposta à mensagem' if x.get('msg') else 'Comentário geral'),txt(x)) for x in b['geral'] if not x.get('trocado')]
    if b.get('rascunho_msg','').strip(): L.append(('','Resposta à mensagem',b['rascunho_msg'].strip()))
    if b.get('rascunho','').strip(): L.append(('','Comentário geral',b['rascunho'].strip()))
    lista='<section><h2>Comentários</h2>'+''.join(f'<div><b>{n}</b><p><small>{e(o)}</small>{e(t)}</p></div>' for n,o,t in L)+'</section>' if L else ''
    return f"""<!doctype html><html lang="pt-BR"><meta charset="utf8"><title>{e(b['titulo'])}</title><style>
@font-face{{font-family:Inter;src:local('SuisseIntl-Regular'),local('Suisse Intl Regular'),url(/fixo/Inter-Regular.woff2)}}@font-face{{font-family:Inter;font-weight:500;src:local('SuisseIntl-SemiBold'),local('Suisse Intl SemiBold'),url(/fixo/Inter-Medium.woff2)}}
*{{margin:0;box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}}html,body{{overflow:hidden;background:#EBEBEB}}
#tudo{{width:1800px;transform-origin:0 0;font:400 26px/1.45 Inter,sans-serif;color:#212833}}#tela{{position:relative;width:1800px}}iframe{{display:block;width:1800px;height:900px;border:0}}svg{{position:absolute;left:0;top:0;width:100%;height:100%}}
.pin{{position:absolute;width:46px;height:46px;margin-top:-46px;border-radius:23px 23px 23px 3px;background:#1461ED;color:#fff;border:3px solid #fff;font:500 20px/40px Inter;text-align:center;text-decoration:none}}
section{{position:relative;background:#fff;padding:90px var(--m,96px) 100px;box-shadow:4px 4px #fff}}html:has(section),body:has(section){{background:#fff}}h2{{font-weight:400;font-size:56px;line-height:1.1;letter-spacing:-.025em;color:#1461ED;margin-bottom:44px}}section div{{display:grid;grid-template-columns:46px minmax(0,1100px);gap:28px;padding:28px 0;border-top:2px solid #EBEBEB}}section b{{font-weight:500;font-size:20px;line-height:46px;height:46px;border-radius:23px;text-align:center;color:#fff;background:#1461ED}}section b:empty{{background:none}}section p{{white-space:pre-wrap;overflow-wrap:anywhere;padding-top:4px}}small{{display:block;font-size:21px;color:rgba(33,40,51,.68);margin-bottom:4px}}
</style><div id="tudo"><div id="tela"><iframe src="/b/{e(i)}/v{v}/index.html" scrolling="no" sandbox="allow-same-origin"></iframe><svg viewBox="0 0 1800 {H}" preserveAspectRatio="none" fill="none" stroke-linecap="round" stroke-linejoin="round">{riscado(T,H)}</svg>{pinos}</div>{lista}</div>
<script>const M={J},f=document.querySelector('iframe'),t=document.getElementById('tudo'),pg=document.head.appendChild(document.createElement('style'))
function mede(){{const d=f.contentDocument;f.style.height=Math.max(d.body.scrollHeight,100)+'px';const m=parseFloat(f.contentWindow.getComputedStyle(d.body).paddingLeft);t.style.setProperty('--m',(m>=40&&m<=300?m:96)+'px');const h=t.offsetHeight,z=Math.min(.75,19000/h);t.style.transform=`scale(${{z}})`;document.body.style.height=Math.floor(h*z)+'px';pg.textContent=`@page{{size:${{1800*z}}px ${{Math.ceil(h*z)+1}}px;margin:0}}`}}
onload=()=>{{const d=f.contentDocument;d.head.append(Object.assign(d.createElement('style'),{{textContent:'*{{-webkit-print-color-adjust:exact!important;animation:none!important;transition:none!important}}'}}));d.querySelectorAll('img').forEach(i=>i.loading='eager');d.querySelectorAll('[data-op]').forEach(o=>o.classList.toggle('on',M[o.dataset.grupo]==o.dataset.op));d.querySelectorAll('a[href]').forEach(a=>{{if(!/^(https?|mailto):$/.test(a.protocol)||a.host==location.host)a.removeAttribute('href')}});mede();document.fonts.ready.then(mede);d.fonts.ready.then(mede);for(const q of[300,1200,2500])setTimeout(mede,q)}}</script></html>"""
def notas(B,I):
    """Troca os números do PDF, que o navegador grava como links, por notas de verdade: abrem com um clique, ou ao passar o mouse, no leitor de PDF. Os objetos novos entram no fim do arquivo, como o formato prevê."""
    N={x['n']:x for x in I}; novo={}; h=lambda t:b'<'+(b'\xfe\xff'+t.encode('utf-16-be','replace')).hex().encode()+b'>'
    for o in re.finditer(rb'\n(\d+) 0 obj\n(<</Type /Annot\b.*?>>)\nendobj',B,re.S):
        q=re.search(rb'/URI \(http://nota\.invalid/(\d+)\)',o[2]); r=re.search(rb'/Rect (\[[^\]]+\])',o[2])
        if not q or not r or int(q[1]) not in N: continue
        x=N[int(q[1])]; k=re.search(rb'/StructParent \d+',o[2]); t=(x['ref']+'\n' if x.get('ref') else '')+(x.get('novo') or x['texto'])
        novo[int(o[1])]=b'<</Type /Annot /Subtype /Text /Name /Comment /F 28 /Open false /C [0.078 0.38 0.929] /CA 1 /Rect '+r[1]+b' /T '+h(f'Comentário {x["n"]}')+b' /Contents '+h(t)+b' /NM '+h(f'comentario-{x["n"]}')+b' /AP <</N @AP 0 R>> '+(k[0] if k else b'')+b'>>'
    a=re.search(rb'trailer\s*<<(.*?)>>\s*startxref\s+(\d+)\s+%%EOF\s*$',B,re.S)
    if not novo or not a: return B
    n=int(re.search(rb'/Size (\d+)',a[1])[1]); ob={k:v.replace(b'@AP',str(n).encode()) for k,v in novo.items()}; ob[n]=b'<</Type /XObject /Subtype /Form /BBox [0 0 1 1] /Length 0>>\nstream\n\nendstream'  # o número já está desenhado na página
    B=B.rstrip()+b'\n'; X=b'xref\n'
    for k in sorted(ob): X+=f'{k} 1\n{len(B):010d} 00000 n \n'.encode(); B+=f'{k} 0 obj\n'.encode()+ob[k]+b'\nendobj\n'
    return B+X+b'trailer\n<<'+re.sub(rb'/Size \d+',f'/Size {n+1}'.encode(),a[1])+b'\n/Prev '+a[2]+b'>>\nstartxref\n'+str(len(B)).encode()+b'\n%%EOF\n'
def exporta(q):
    """Grava o item em PDF na pasta Downloads, com o nome dele. Nunca grava por cima de outro arquivo."""
    b=le(q['id']); n=navegador()
    if not n: return dict(erro='Para exportar em PDF, este computador precisa do Chrome ou do Edge.')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        a=os.path.join(t,'item.pdf')
        try: subprocess.run([n,'--headless=new','--disable-gpu','--no-first-run','--no-pdf-header-footer','--virtual-time-budget=8000',f'--user-data-dir={os.path.join(t,"p")}',f'--print-to-pdf={a}',f'{URL}/papel/{b["id"]}'],capture_output=True,timeout=90,creationflags=0x08000000 if os.name=='nt' else 0)
        except (OSError,subprocess.TimeoutExpired): pass
        if not os.path.exists(a): return dict(erro='O navegador não conseguiu gerar o PDF. Tente de novo.')
        B=notas(open(a,'rb').read(),[x for x in b['itens'] if x['v']==len(b['versoes'])])
    d=baixados(); os.makedirs(d,exist_ok=True); nome=re.sub(r'\s+',' ',re.sub(r'[<>:"/\\|?*\x00-\x1f]',' ',b['titulo'])).strip(' .')[:120] or 'Item'; k=1
    while True:
        f=nome+(f' ({k})' if k>1 else '')+'.pdf'
        try:
            with open(os.path.join(d,f),'xb') as g: g.write(B)
            return dict(nome=f)
        except FileExistsError: k+=1
def camada(i,q):
    """Página só com o layout e o desenho por cima (/desenho/ID?v=1&y=0): é o que vira imagem."""
    b=le(i); v=int(q.get('v',[len(b['versoes'])])[0]); y=int(q.get('y',[0])[0]); T=[x for x in b.get('desenho',[]) if x['v']==v and x['estado']!='rascunho']; H=max([x['h'] for x in T] or [2000])
    s=riscado(T,H)
    return f'<!doctype html><meta charset="utf8"><title>Desenho</title><style>*{{margin:0}}body{{overflow:hidden;background:#EBEBEB}}div{{position:relative;width:1800px;height:{H}px;margin-top:-{y}px}}iframe,svg{{position:absolute;left:0;top:0;width:1800px;height:{H}px;border:0}}</style><div><iframe src="/b/{i}/v{v}/index.html" scrolling="no" sandbox="allow-same-origin"></iframe><svg viewBox="0 0 1800 {H}" fill="none" stroke-linecap="round" stroke-linejoin="round">{s}</svg></div>'
def novos(bs,tudo=False,F=None):
    o=[]
    for b in bs:
        I=[x for x in b['itens'] if tudo or x['estado']=='enviado']; G=[x for x in b['geral'] if tudo or x['estado']=='enviado']; R=[x for x in b.get('desenho',[]) if x['estado']=='enviado' or(tudo and x['estado']!='rascunho')]
        if not I and not G and not R and not (b['estado']=='enviado' and not tudo): continue
        o.append(f"## {b['id']} v{len(b['versoes'])}"); N=len(b['versoes'])
        if b.get('entrou'): o.append(f'(a v{N} entrou no ar agora. A pessoa respondeu olhando a versão anterior e ainda não viu a v{N})')
        r=b.get('resp') or(b['versoes'][-1].get('resp') if tudo else '')
        if r:
            o.append('resposta: '+VER[r])
        f=sem_marcar(b) if not b.get('entrou') and b['versoes'][-1].get('env') else []
        if f: o.append('sem marcar: '+'; '.join(f)+'. Ela já enviou: vale o que comentou aqui ou resolveu com você no chat. Se ainda houver dúvida, publique um item novo só com ela')
        for x in I: o.append(f"{x['n']}{' (na v%d)'%x['v'] if x['v']<N else ''} [{x['ref'] or 'solto'}"+(f" | \"{x['trecho']}\"" if x.get('trecho') else '')+f"] {corrigido(x)}"+(f"  => {x['resposta']}" if tudo and x.get('resposta') else ''))
        for v in sorted({x['v'] for x in R}):
            H,Q=quadros(b,[x for x in R if x['v']==v]); k=int(time.time())
            for n,(y,h,r) in enumerate(Q+([(0,min(H,16000),['página inteira, abrir só se precisar'])] if len(Q)>1 or H>Q[0][1] else []),1):
                a=os.path.join(DADOS,b['id'],f'desenho-v{v}-{k}-{n}.png'); o.append(f"desenho {n} [{' | '.join(r)}] {a}")
                if F is not None: F.append((f"{URL}/desenho/{b['id']}?v={v}&y={y}",a,h))
        for x in G: o.append(f"{'resposta à sua mensagem' if x.get('msg') else 'geral'}: {corrigido(x)}")
        if not I and not G and not R and not r: o.append('aprovou este item sem comentários ("Está tudo certo neste item"). Vale só para este item; os outros da conversa continuam esperando')
    return '\n'.join(o)
def marca_lido(chat):
    for b in do_chat(chat):
        if b['estado']=='enviado' or any(x['estado']=='enviado' for x in partes(b)):
            for x in partes(b):
                if x['estado']=='enviado': x['estado']='lido'
            b.pop('entrou',None); b.pop('resp',None); b['estado']='lido'; grava(b)
def ler(a):
    F=[]
    with Trava():
        t=novos(do_chat(a.chat),a.tudo,F)
        if not a.tudo: marca_lido(a.chat)
    fotografa(F); print(t or 'nada novo')
def esperar(a):
    c=cid(a.chat); e=escuta(c); k=0
    try:
        while True:
            open(e,'w').close()
            if k%15==0: garantir()
            k+=1
            with Trava():
                p=any(b['estado']=='enviado' for b in do_chat(a.chat))
                if p: F=[]; t=novos(do_chat(a.chat),F=F); marca_lido(a.chat)
            if p: fotografa(F); print(t); return
            time.sleep(2)
    finally:
        try: os.remove(e)
        except OSError: pass
def responder(a):
    with Trava():
        b=le(a.id)
        if nao_lido(b): sys.exit('NÃO RESPONDI: '+NAO_LI.format(a.id,b['chat']))
        for r in a.respostas:
            n,t=r.split('=',1)
            if n.strip()=='geral':
                for x in b['geral'][:-1]:
                    if x['estado'] in('enviado','lido'): x['estado']='feito'
                if b['geral']: b['geral'][-1].update(resposta=t.strip(),estado='feito')
            elif n.strip()=='desenho':
                for x in b.get('desenho',[]):
                    if x['estado'] in('enviado','lido'): x.update(resposta=t.strip(),estado='feito')
            else:
                x=[x for x in b['itens'] if x['n']==int(n)]
                if not x: print('não existe:',n); continue
                x[0].update(resposta=t.strip(),estado='feito')
        R=[r.split('=',1) for r in a.respostas]; duvida=any('?' in x[1] for x in R); u=b['geral'][-1] if b['geral'] else {}
        conversa=duvida or any(x[0].strip()!='geral' for x in R) or(u.get('v')==len(b['versoes']) and bool(proprio(u['texto']).strip()))  # há o que ler: resposta a um comentário, ou pergunta
        so_texto=sem_marcar(b) if b['versoes'][-1].get('env') else []
        nov=False; quieto=False
        if duvida: b['versoes'][-1].pop('visto',None)  # pergunta da conversa: volta a ser novidade
        if not any(x['estado'] in('enviado','lido') for x in partes(b)):
            if b['estado'] in('enviado','lido'):  # a pessoa já respondeu: só volta a cobrar se ainda faltar decisão
                u=b['versoes'][-1]; nov=bool(u.get('env')) or sem_decisao(b); u.pop('nov',None)  # enviou, fechou: escolha sem marcar foi comentada ou resolvida em outro lugar
                quieto=nov and(conversa or bool(u.get('versao')) or not resolveu(b)) and not duvida  # a pessoa já respondeu e a conversa só contou o que fez: fica no item, sem aviso
                if quieto: nov=False; b['versoes'][-1]['retorno']=agora()
                if nov: b['versoes'][-1]['nov']=True
            if quieto: b['estado']='lido'
            elif conversa or not resolveu(b): b['estado']='usuario'
            else: nov=False; b['estado']='lido'  # aprovou ou escolheu tudo, sem comentar: "recebido" não vira aviso
        grava(b)
    print('ok')
    if duvida: print('AVISO: se isso é uma dúvida para a pessoa, publique em um item novo, só com a dúvida. Pergunta dentro de resposta não cobra e pode passar.')
    if quieto: print('A resposta ficou no item como "Claude respondeu", sem avisar a pessoa. O que ela precisa ver ou decidir vai em um item novo.')
    if nov: print(AVISO_NOV+a.id)
    if so_texto: print(f'AVISO: a pessoa enviou sem marcar opção em: {" / ".join(so_texto)}. Ela já comentou ou resolveu em outro lugar, e o item não cobra de novo. Se ainda houver dúvida, publique um item novo só com ela, com o contexto.')
    lembra(b['chat'])
def pedir_ok(a):
    with Trava():
        for i in a.ids:
            b=le(i); v=b['versoes'][-1]
            if v.get('env'): print(f'NÃO PEDI: a pessoa já enviou a resposta da v{v["n"]} de {i}, e nada mudou desde então. Se falta decidir algo, publique um item novo, só com isso.'); continue
            for k in('nov','resp','resto_ok','env','visto','versao','retorno'): v.pop(k,None)
            v['pede']=True; b['estado']='usuario'; grava(b); print('ok',i)

def consulta(a):
    with Trava():
        for i in a.ids: b=le(i); b['estado']='consulta'; grava(b)
    print('ok')
def apagar(a):
    with Trava():
        for i in a.ids:
            if favorito(le(i)) and not a.mesmo_assim: print(f'NÃO apagado: {i} é favorito da pessoa. Pergunte a ela antes; com o ok, use --mesmo-assim'); continue
            if falta_enviar(le(i)) and not a.mesmo_assim: print(f'NÃO apagado: {i} tem resposta da pessoa ainda não enviada. Pergunte a ela antes; com o ok, use --mesmo-assim'); continue
            os.makedirs(os.path.join(DADOS,'.lixo'),exist_ok=True); shutil.move(os.path.join(DADOS,i),os.path.join(DADOS,'.lixo',f'{i}-{int(time.time())}')); print('apagado:',i)

# ---------- favoritos: ficam fora da limpeza ----------
# o item guarda a própria marca (vai e volta da lixeira com ele); a conversa inteira fica em dados/.favoritos.json e vale também para o que ela publicar depois
def favoritas():
    try: return [str(c) for c in json.load(open(os.path.join(DADOS,'.favoritos.json'),encoding='utf8'))]
    except (OSError,ValueError,TypeError): return []
def favorito(b,F=None): return bool(b.get('fav')) or b['chat_id'] in(favoritas() if F is None else F)

# ---------- espaço: quanto cada conversa ocupa, abrir a pasta, lixeira ----------
LIXO=os.path.join(DADOS,'.lixo'); NO_LIXO=re.compile(r'([a-z0-9-]+(?:__[a-z0-9-]+)?)-(\d{10})(\.versoes)?')
def pesa(p):
    n=0
    for a,_,F in os.walk(p):
        for f in F:
            try: n+=os.path.getsize(os.path.join(a,f))
            except OSError: pass
    return n
def velhas(b):
    """Pastas de versões que já saíram do ar. Fica a atual, a que espera para entrar e a que ainda tem comentário ou desenho em aberto."""
    fica={b['versoes'][-1]['n'],b.get('espera',{}).get('n')}|{x.get('v') for x in partes(b) if x['estado']!='feito'}
    return [p for v in b['versoes'] if v['n'] not in fica and os.path.isdir(p:=os.path.join(DADOS,b['id'],f"v{v['n']}"))]
def espaco():
    I=[]; F=favoritas()
    for b in todos():
        d=os.path.join(DADOS,b['id']); h=os.path.join(d,'historico.jsonl')
        I.append(dict(id=b['id'],chat=b['chat'],chat_id=b['chat_id'],pasta=b['pasta'],titulo=b['titulo'],estado='visto' if b['estado']=='usuario' and b['versoes'][-1].get('visto') else b['estado'],tam=pesa(d),antigas=sum(map(pesa,velhas(b))),n_antigas=len(velhas(b)),versoes=len(b['versoes']),coment=len(b['itens']),desenhos=len(b.get('desenho',[])),
            falta=falta_enviar(b),fav=bool(b.get('fav')),fav_chat=b['chat_id'] in F,uso=max(b['versoes'][-1].get('c',0),os.path.getmtime(h) if os.path.exists(h) else 0)))
    L=[]
    for n in os.listdir(LIXO) if os.path.isdir(LIXO) else []:
        m=NO_LIXO.fullmatch(n)
        if not m: continue
        d=os.path.join(LIXO,n)
        try: b=json.load(open(os.path.join(DADOS,m[1]) + '/bloco.json' if m[3] else os.path.join(d,'bloco.json'),encoding='utf8'))
        except (OSError,ValueError): b={}
        L.append(dict(nome=n,titulo=b.get('titulo',m[1]),chat=b.get('chat',''),tam=pesa(d),em=int(m[2]),versoes=len(os.listdir(d)) if m[3] else 0,volta=bool(b) if m[3] else not os.path.exists(arq(m[1]))))
    return dict(itens=I,lixo=sorted(L,key=lambda x:-x['em']),livre=shutil.disk_usage(DADOS).free)
def some(n):
    """Apaga de vez algo que já está na lixeira."""
    if not NO_LIXO.fullmatch(n): raise ValueError('nome')
    def solta(f,p,_): os.chmod(p,0o700); f(p)
    shutil.rmtree(os.path.join(LIXO,n),onerror=solta)
def abre_pasta(p,marca=False):
    if os.name=='nt': subprocess.Popen(f'explorer /select,"{p}"' if marca else ['explorer',p])
    elif sys.platform=='darwin': subprocess.Popen(['open','-R',p] if marca else ['open',p])
    else: subprocess.Popen(['xdg-open',os.path.dirname(p) if marca else p])
def mexe_espaco(p,q):
    """abre: mostra a pasta. lixeira: tira do hub (ids, ou só as versões antigas deles), com de_vez já libera o espaço. Com poupa, os favoritos ficam mesmo que venham na lista. restaura e esvazia: nomes da lixeira. favorita: a conversa inteira."""
    if p=='abre':
        ids=[le(i)['id'] for i in list(q.get('ids',[]))[:200]]
        if q.get('lixo'): os.makedirs(LIXO,exist_ok=True); abre_pasta(LIXO)
        elif len(ids)==1: abre_pasta(os.path.join(DADOS,ids[0]))
        elif ids: abre_pasta(os.path.join(DADOS,sorted(ids)[0]),True)
        else: abre_pasta(DADOS)
        return {}
    feitos=[]
    with Trava():
        if p=='lixeira':
            os.makedirs(LIXO,exist_ok=True); k=int(time.time())
            for i in list(q['ids'])[:200]:
                b=le(i)
                if q.get('poupa') and favorito(b): continue
                n=f'{i}-{k}'+('.versoes' if q.get('versoes') else ''); d=os.path.join(LIXO,n)
                if q.get('versoes'):
                    V=velhas(b)
                    if not V: continue
                    os.makedirs(d,exist_ok=True)
                    for v in V: os.replace(v,os.path.join(d,os.path.basename(v)))
                    feitos.append(n)
                else: os.replace(os.path.join(DADOS,i),d); feitos+=[] if falta_enviar(b) else [n]  # resposta não enviada nunca some direto: fica na lixeira
            if q.get('de_vez'):
                for n in feitos: some(n)
        elif p=='restaura':
            for n in list(q['nomes'])[:200]:
                m=NO_LIXO.fullmatch(n); d=os.path.join(LIXO,n)
                if not m or not os.path.isdir(d): raise ValueError('nome')
                if m[3]:
                    le(m[1])
                    for v in os.listdir(d):
                        if not os.path.exists(f:=os.path.join(DADOS,m[1],v)): os.replace(os.path.join(d,v),f)
                    some(n)
                elif os.path.exists(arq(m[1])): raise ValueError('já existe')
                else:
                    f=os.path.join(DADOS,m[1])
                    if os.path.isdir(f): os.rmdir(f)
                    os.replace(d,f)
        elif p=='esvazia':
            for n in list(q['nomes'])[:500]: some(n)
        elif p=='favorita':
            c=str(q['chat_id'])
            if not do_chat(c): raise KeyError(c)
            F=[x for x in favoritas() if x!=c]+([c] if q.get('v') else []); t=os.path.join(DADOS,'.favoritos.json'); json.dump(F,open(t+'.tmp','w',encoding='utf8'),ensure_ascii=False); os.replace(t+'.tmp',t)
        else: raise KeyError(p)
    return espaco()

# ---------- atualização ----------
def baixa(u,**h):
    try: return ur.urlopen(ur.Request(u,headers={'User-Agent':'hub-de-aprovacoes',**h}),timeout=20).read()
    except Exception:  # Python sem certificados (comum no Mac): tenta pelo curl
        r=subprocess.run(['curl','-fsSL','-m','30','-A','hub-de-aprovacoes',*[x for k,v in h.items() for x in('-H',f'{k}: {v}')],u],capture_output=True,creationflags=0x08000000 if os.name=='nt' else 0)
        if r.returncode: raise RuntimeError('sem acesso ao GitHub')
        return r.stdout
nosso=lambda n:n in('hub.py','app.html','modelo.html','README.md') or re.fullmatch(r'fixo/[\w.-]+',n)
def atualizar(a=None):
    """Troca os arquivos do hub pela versão principal do GitHub. Nunca toca em dados/. A versão de antes fica em anterior/."""
    va=os.path.join(AQUI,'.versao'); tem=open(va).read().strip() if os.path.exists(va) else ''
    sha=baixa(f'https://api.github.com/repos/{REPO}/commits/main',Accept='application/vnd.github.sha').decode().strip()
    if not re.fullmatch(r'[0-9a-f]{40}',sha): raise RuntimeError('resposta estranha do GitHub')
    if sha==tem:
        if a: print('já está na versão mais nova')
        return
    z=zipfile.ZipFile(io.BytesIO(baixa(f'https://codeload.github.com/{REPO}/zip/{sha}'))); novo={}
    for i in z.infolist():
        n=i.filename.split('/',1)[-1]
        if not i.is_dir() and nosso(n): novo[n]=z.read(i)
    if not {'hub.py','app.html','fixo/logo.png'}<=set(novo): raise RuntimeError('versão nova incompleta')
    with tempfile.TemporaryDirectory() as t:  # só entra se o código novo abrir
        open(os.path.join(t,'hub.py'),'wb').write(novo['hub.py'])
        if subprocess.run([sys.executable,os.path.join(t,'hub.py'),'-h'],capture_output=True,timeout=30,creationflags=0x08000000 if os.name=='nt' else 0).returncode: raise RuntimeError('versão nova com erro, fica a atual')
    mudou=[]
    for n,c in sorted(novo.items(),key=lambda x:x[0]=='hub.py'):
        f=os.path.join(AQUI,*n.split('/'))
        if os.path.exists(f):
            if open(f,'rb').read()==c: continue
            k=os.path.join(AQUI,'anterior',*n.split('/')); os.makedirs(os.path.dirname(k),exist_ok=True); shutil.copy2(f,k)
        os.makedirs(os.path.dirname(f),exist_ok=True); open(f+'.tmp','wb').write(c); os.replace(f+'.tmp',f); mudou.append(n)
    open(va,'w').write(sha)
    if a: print('atualizado: '+(', '.join(mudou) or 'nada mudou nos arquivos'))
mimetypes.add_type('image/webp','.webp'); NOVA=dict(sha='',de='')
def instalada():
    try: return open(os.path.join(AQUI,'.versao')).read().strip()
    except OSError: return ''
def ha_nova():
    """Só pergunta ao GitHub qual é a versão mais nova. Instalar é com a pessoa: python hub.py atualizar."""
    i=instalada()
    if i: NOVA.update(sha=baixa(f'https://api.github.com/repos/{REPO}/commits/main',Accept='application/vnd.github.sha').decode().strip(),de=i)
def ligado():
    """O CLAUDE.md da pasta onde o hub mora (.claude) já fala do hub? Vale qualquer redação: a pessoa pode ter mudado a linha."""
    try: return bool(re.search(r'hub[- ]de[- ]aprova[cç][oõ]es|localhost:4747',open(os.path.join(os.path.dirname(AQUI),'CLAUDE.md'),encoding='utf-8',errors='replace').read(),re.I))
    except OSError: return False
def tem_nova(): i=instalada(); return bool(i and re.fullmatch(r'[0-9a-f]{40}',NOVA['sha']) and NOVA['de']==i!=NOVA['sha'])  # instalou depois da última pergunta: a resposta guardada é velha
def vigia(srv):
    eu=os.path.abspath(__file__); m=os.path.getmtime(eu); k=0
    while True:
        time.sleep(5)
        if k%720==0 and not os.environ.get('HUB_SEM_ATUALIZAR'):  # ao abrir e de hora em hora
            try: ha_nova()
            except Exception: pass
        k+=1
        try: mudou=os.path.getmtime(eu)!=m
        except OSError: continue
        if mudou: srv.troca=True; srv.shutdown(); return

# ---------- página ----------
def momento(q):
    """Comentário em vídeo: o segundo (tempo) e qual vídeo da página (filme, a partir de 0)."""
    if q.get('tempo') is None: return {}
    return dict(tempo=round(min(1e6,max(0.0,float(q['tempo']))),3),filme=min(999,max(0,int(q.get('filme') or 0))))
def acao(p,q):
    with Trava():
        b=le(q['id']); V=len(b['versoes']); V=min(V,max(1,int(q.get('v') or V))) if p in('pino','traco') else V  # o comentário fica na versão em que foi feito
        with open(os.path.join(DADOS,b['id'],'historico.jsonl'),'a',encoding='utf8') as h: h.write(json.dumps({'em':time.strftime('%Y-%m-%d %H:%M:%S'),'acao':p,**{k:v for k,v in q.items() if k not in('id','em','acao')}},ensure_ascii=False)+'\n')  # rede de segurança: tudo que a pessoa faz fica registrado
        if p=='pino':
            t=str(q['texto']).strip()[:4000]
            if q.get('n'):
                x=[x for x in b['itens'] if x['n']==q['n'] and x['estado']=='rascunho'][0]; x['texto']=t
            else:
                b['itens'].append(dict(n=b['prox'],v=V,ref=str(q.get('ref',''))[:120],trecho=str(q.get('trecho',''))[:80],x=float(q['x']),y=float(q['y']),texto=t,em=agora(),estado='rascunho',**momento(q))); b['prox']+=1
        elif p=='corrige':  # muda o que já foi enviado. Até o próximo Enviar, continua valendo o texto antigo
            x=next((x for x in b['itens'] if x['n']==q['n']),None) if q.get('n') else b['geral'][int(q['g'])]
            t=str(q['texto']).strip()[:20000]
            if x and x['estado']!='rascunho' and not x.get('trocado'):
                if t and t!=(x['texto'] if q.get('n') else proprio(x['texto'])).strip(): x['novo']=t
                else: x.pop('novo',None)
        elif p=='mover':  # só enquanto a conversa não leu; depois ela já trabalhou com o ponto antigo
            x=next((x for x in b['itens'] if x['n']==q['n'] and x['estado'] in('rascunho','enviado')),None)
            if x: x.pop('tempo',None); x.pop('filme',None); x.update(**momento(q),x=min(1,max(0,float(q['x']))),y=min(1,max(0,float(q['y']))),ref=str(q.get('ref',''))[:120],trecho=str(q.get('trecho',''))[:80])
        elif p=='limpar':
            b['itens']=[x for x in b['itens'] if x['estado']!='rascunho']; b['desenho']=[x for x in b.get('desenho',[]) if x['estado']!='rascunho']
        elif p=='volta':  # desfazer: devolve o que a pessoa tinha apagado e ainda não enviou
            for x in q.get('itens',[])[:500]:
                n=int(x['n'])
                if 0<n<b['prox'] and not any(y['n']==n for y in b['itens']): b['itens'].append(dict(n=n,v=min(V,max(1,int(x['v']))),ref=str(x.get('ref',''))[:120],trecho=str(x.get('trecho',''))[:80],x=min(1,max(0,float(x['x']))),y=min(1,max(0,float(x['y']))),texto=str(x['texto'])[:4000],em=str(x.get('em') or agora())[:20],estado='rascunho',**momento(x)))
            b['itens'].sort(key=lambda x:x['n'])
            for x in q.get('desenho',[])[:500]: b.setdefault('desenho',[]).append(novo_traco(x,V))
        elif p=='apagar': b['itens']=[x for x in b['itens'] if not(x['n']==q['n'] and x['estado']=='rascunho')]
        elif p=='traco':
            b.setdefault('desenho',[]).append({**novo_traco({**q,'v':V},V),'em':agora()})
        elif p=='ajusta':  # pontas de uma reta, seta ou forma ainda não enviada
            x=next((x for x in b.get('desenho',[]) if x.get('k')==q['k'] and x['estado']=='rascunho' and x.get('f','livre')!='livre'),None)
            if x and len(q['p'])==2: x.update(p=[[min(1,max(0,float(c))) for c in k[:2]] for k in q['p']],ref=str(q.get('ref',''))[:120])
        elif p=='destraco':  # um traço (k, ou n e p0 nos antigos, sem k), todos ou o último
            R=[x for x in b.get('desenho',[]) if x['estado']=='rascunho']
            fora=R if q.get('todos') else [x for x in R if x.get('k')==q['k']] if q.get('k') else [x for x in R if len(x['p'])==q['n'] and x['p'][0]==q['p0']][:1] if q.get('p0') else R[-1:]
            b['desenho']=[x for x in b.get('desenho',[]) if not any(x is y for y in fora)]
        elif p=='ignora':  # some da lista de pendências até a conversa publicar versão nova ou responder
            if b['estado'] in('usuario','ignorado'): b['estado']='ignorado' if q.get('v') else 'usuario'
        elif p=='visto':  # novidade lida: sai do aviso, sem contar como aprovação nem avisar a conversa. Vale só para esta versão
            u=b['versoes'][-1]
            if q.get('n') and q['n']!=u['n']: pass  # abriu a versão anterior: a nova continua sendo novidade
            elif q.get('v') and u.get('nov') and b['estado']=='usuario': u['visto']=True; b.pop('depois',None)
            else: u.pop('visto',None)
        elif p=='veredito':  # aprovado, reprovado ou observação: rascunho até a pessoa enviar
            if q.get('r') in VER: b['veredito']=q['r']
            else: b.pop('veredito',None)
        elif p=='favorito':  # fica fora da limpeza de histórico; a conversa não é avisada
            if q.get('v'): b['fav']=True
            else: b.pop('fav',None)
        elif p=='depois':  # lembrete da própria pessoa: não muda o aviso nem a contagem, e a conversa não é avisada
            if q.get('v'): b['depois']=True
            else: b.pop('depois',None)
        elif p=='geral': b['rascunho_msg' if q.get('msg') else 'rascunho']=str(q['texto'])[:20000]
        elif p=='marca' and 'muda' in q:  # só o que mudou, para uma aba não apagar o que a outra marcou
            m=b.setdefault('marcas',{})
            for k,v in list(dict(q['muda']).items())[:200]:
                if v: m[str(k)[:500]]=str(v)[:500]
                else: m.pop(str(k)[:500],None)
        elif p=='versao':
            if b.get('espera'): entra(b,True); b['estado']='lido' if b['versoes'][-1].get('versao') and not b['marcas'] and not b.get('rascunho') and not b.get('rascunho_msg') else 'usuario'
        elif p=='marca': b['marcas']={str(k)[:500]:str(v)[:500] for k,v in list(dict(q['marcas']).items())[:200] if v}
        elif p=='responde':  # um clique: tudo aprovado, resto aprovado, reprovado ou observação. Rascunho até enviar; r vazio desmarca e volta ao que foi enviado
            m,e=b.setdefault('marcas',{}),b.setdefault('marcas_env',{}); so=lambda d:{k:v for k,v in d.items() if k.endswith(RESTO)}
            if q.get('r') in('tudo','resto','reprovado','observacao'):
                b.setdefault('antes',so(e))
                for k in so(m): m.pop(k)
                b.pop('veredito',None)
                if q['r']=='resto': m['Item inteiro'+RESTO]='está ok'; e.pop('Item inteiro'+RESTO,None)
                else: b['veredito']='aprovado' if q['r']=='tudo' else q['r']
            else:
                a=b.pop('antes',None); b.pop('veredito',None)
                if a is not None: e.update(a)
                for k in so(m): m.pop(k)
                m.update(so(e))
        elif p=='enviar':
            if q.get('texto') is not None: b['rascunho']=str(q['texto'])[:20000]
            if q.get('texto_msg') is not None: b['rascunho_msg']=str(q['texto_msg'])[:20000]
            for x in b['itens']+b.get('desenho',[]):
                if x['estado']=='rascunho': x['estado']='enviado'
            reenvia(b); tm=b.pop('rascunho_msg','').strip()
            if tm: b['geral'].append(dict(v=len(b['versoes']),texto=tm,em=agora(),estado='enviado',msg=True))  # resposta à mensagem da conversa
            t=b['rascunho'].strip(); m=b.get('marcas',{})
            sep=lambda d:({k:v for k,v in d.items() if not k.endswith(RESTO)},{k:v for k,v in d.items() if k.endswith(RESTO)}); (esc,res),(esc0,res0)=sep(m),sep(b.get('marcas_env',{}))
            if esc!=esc0: t=(t+'\n' if t else '')+'Marcados: '+('; '.join(f'{k} = {v}' for k,v in esc.items()) or 'nenhum')
            if res!=res0: t=(t+'\n' if t else '')+'O que não foi comentado: '+(do_resto(res) or 'desmarcou o que tinha dito antes')
            b['marcas_env']=dict(m); b['versoes'][-1].update(resto_nao=any(v!='está ok' for v in res.values()),resto_ok=bool(res) and all(v=='está ok' for v in res.values()))
            if t: b['geral'].append(dict(v=len(b['versoes']),texto=t,em=agora(),estado='enviado'))
            b['rascunho']=''; b['estado']='enviado'; b.pop('depois',None); b['versoes'][-1]['env']=True; b['versoes'][-1].pop('retorno',None); b.pop('resp',None)
            if b.pop('antes',None) is not None: b['versoes'][-1].pop('resp',None)  # respondeu de novo: vale só a última
            if b.get('veredito'): b['resp']=b['versoes'][-1]['resp']=b.pop('veredito')
            if b.get('espera'): entra(b,False); b['entrou']=True
        else: raise KeyError(p)
        grava(b); return veste(b)
# a página de uma análise só mostra: não roda script nem fala com fora, nem aberta direto no navegador
ISOLA="sandbox allow-same-origin; default-src 'none'; img-src 'self' data:; media-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; form-action 'none'; base-uri 'none'; frame-ancestors 'self'"
# vídeo sem largura abre no tamanho do arquivo (1080 x 1920) e cobre a coluna ao lado: cabe na coluna e na tela, e o estilo da página manda mais (:where)
ESPACO_FILME=b'<style>:where(video){max-width:100%}:where(video[width][height]){height:auto}:where(video:not([width],[height])){max-height:1000px}video{margin-bottom:270px!important}</style>'  # a margem é o lugar dos controles que a página do hub põe embaixo de cada vídeo
class H(BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def sai(s,c,corpo,tipo='application/json; charset=utf-8',protege=False,mais={}):
        if not isinstance(corpo,bytes): corpo=(corpo if isinstance(corpo,str) else json.dumps(corpo,ensure_ascii=False)).encode('utf8')
        s.send_response(c); s.send_header('Content-Type',tipo); s.send_header('Content-Length',str(len(corpo))); s.send_header('Cache-Control','no-store'); s.send_header('X-Content-Type-Options','nosniff'); s.send_header('X-Hub','menu')  # o que este hub sabe fazer: quem o encaixa confere antes de pedir
        s.send_header('Content-Security-Policy',ISOLA if protege else "frame-ancestors 'self'"); s.send_header('X-Frame-Options','SAMEORIGIN')  # nenhum outro site mostra o hub dentro dele
        for k,v in mais.items(): s.send_header(k,v)
        s.end_headers(); s.wfile.write(corpo)
    def host(s): return s.headers.get('Host') in(f'localhost:{PORTA}',f'127.0.0.1:{PORTA}')
    def arquivo(s,raiz,rel,protege=False):
        f=os.path.realpath(os.path.join(raiz,*up.unquote(rel).split('/'))); r=os.path.realpath(raiz)
        if os.path.commonpath([f,r])!=r or not os.path.isfile(f): return s.sai(404,'{}')
        t=mimetypes.guess_type(f)[0] or 'application/octet-stream'
        if t.startswith(('video/','audio/')): return s.midia(f,t,protege)
        c=open(f,'rb').read()
        if protege and t=='text/html' and b'<video' in c: c+=ESPACO_FILME
        s.sai(200,c,t+('; charset=utf-8' if t=='text/html' else ''),protege)
    def midia(s,f,t,protege):
        """Vídeo e áudio em partes (Range): sem isso o navegador não consegue pular para outro ponto."""
        N=os.path.getsize(f); m=re.fullmatch(r'bytes=(\d*)-(\d*)',s.headers.get('Range','').strip()); de,ate=0,N-1
        if m and (m[1] or m[2]):
            if m[1]: de=int(m[1]); ate=min(int(m[2]),N-1) if m[2] else N-1
            else: de=max(0,N-int(m[2]))
            if de>=N or de>ate: return s.sai(416,b'',t,protege,{'Content-Range':f'bytes */{N}'})
        else: m=None
        with open(f,'rb') as a: a.seek(de); c=a.read(ate-de+1)
        s.sai(206 if m else 200,c,t,protege,{'Accept-Ranges':'bytes',**({'Content-Range':f'bytes {de}-{ate}/{N}'} if m else {})})
    def do_GET(s):
        if not s.host(): return s.sai(403,'{}')
        p=s.path.split('?')[0]
        if p=='/': return s.arquivo(AQUI,'app.html')
        if p=='/abrir': return s.arquivo(os.path.join(AQUI,'fixo'),'abrir.html')
        if p=='/vivo': return s.sai(200,'"revisoes"')
        if p=='/api/tudo':
            for i in up.parse_qs(up.urlparse(s.path).query).get('aberto',[''])[0].split(',')[:30]:
                if re.fullmatch(r'[a-z0-9-]+(__[a-z0-9-]+)?',i) and os.path.exists(arq(i)): open(os.path.join(DADOS,'.aberto-'+i),'w').close()
            B=todos(); return s.sai(200,dict(ir=IR if time.time()-IR.get('em',0)<120 else None,pasta=AQUI.replace(os.sep,'/'),nova=tem_nova(),ligado=ligado(),app=max(os.path.getmtime(os.path.join(AQUI,*f)) for f in(('app.html',),('fixo','analise.css'))),blocos=B,ouvindo=[c for c in {b['chat_id'] for b in B} if ouvindo(c)]))
        if p=='/conversas':  # para o programa que encaixa o hub: só id, nome e quantas esperam, sem nada do conteúdo
            if s.headers.get('Origin') not in(None,URL,f'http://127.0.0.1:{PORTA}'): return s.sai(403,'{}')
            L={}
            for b in todos():
                if b['estado']!='consulta': c=L.setdefault(b['chat_id'],dict(id=b['chat_id'],nome=b['chat'][:80],espera=0)); c['espera']=min(c['espera']+(b['estado']=='usuario' and not b['versoes'][-1].get('nov')),999)
            L=sorted(L.values(),key=lambda c:not c['espera'])[:200]
            while len(json.dumps(L))>60000: L.pop()  # quem lê descarta a lista inteira acima de 64 KB
            return s.sai(200,L)
        if p.startswith('/nome/'):  # também para quem encaixa: o título do item aberto, para o caminho no topo
            if s.headers.get('Origin') not in(None,URL,f'http://127.0.0.1:{PORTA}'): return s.sai(403,'{}')
            b=next((b for b in todos() if b['id']==p[6:]),None); return s.sai(200,dict(nome=b['titulo'][:80])) if b else s.sai(404,'{}')
        if p=='/api/espaco': return s.sai(200,espaco())
        if p.startswith('/fixo/'): return s.arquivo(os.path.join(AQUI,'fixo'),p[6:])
        if p.startswith('/desenho/'):
            try: return s.sai(200,camada(p[9:],up.parse_qs(up.urlparse(s.path).query)),'text/html; charset=utf-8')
            except (KeyError,ValueError): return s.sai(404,'{}')
        if p.startswith('/papel/'):
            try: return s.sai(200,papel(p[7:]),'text/html; charset=utf-8')
            except (KeyError,ValueError,OSError): return s.sai(404,'{}')
        if p.startswith('/b/') and not p.endswith('.json'): return s.arquivo(DADOS,p[3:],True)
        s.sai(404,'{}')
    def do_POST(s):
        # só a própria página pode gravar
        if not s.host() or s.headers.get('Origin') not in(URL,f'http://127.0.0.1:{PORTA}') or 'json' not in s.headers.get('Content-Type',''): return s.sai(403,'{}')
        try:
            q=json.loads(s.rfile.read(min(int(s.headers['Content-Length']),200000))); p=s.path.replace('/api/','')
            s.sai(200,mexe_espaco(p[7:],q) if p.startswith('espaco/') else abrir(q) if p=='abrir' else exporta(q) if p=='pdf' else acao(p,q))
        except OSError as e: s.sai(409,dict(erro='aberto em outro programa' if p.startswith('espaco/') else str(e)))
        except (KeyError,IndexError,ValueError,TypeError) as e: s.sai(400,dict(erro=str(e)))
def no_ar():
    try: return b'revisoes' in ur.urlopen(f'http://127.0.0.1:{PORTA}/vivo',timeout=2).read()
    except Exception: return False
class Servidor(ThreadingHTTPServer):
    request_queue_size=128  # com 5, o padrão, o Windows recusa conexões quando duas janelas abrem juntas, e a página vem sem fonte ou sem o item
    allow_reuse_address=os.name!='nt'  # no Windows, reusar deixaria outro programa abrir a mesma porta
    def server_bind(s):
        if os.name=='nt': s.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()
def sobe():
    fim=time.time()+10
    while True:  # ao trocar de versão, a porta leva um instante para soltar
        try: return Servidor(('127.0.0.1',PORTA),H)
        except OSError:
            if no_ar() or time.time()>fim: return None
            time.sleep(.25)
def endereco():
    """Diz onde o hub está neste computador, para outro programa (como o aplicativo do Board) achar e abrir o mesmo hub."""
    d=os.environ.get('HUB_ENDERECO') or(os.path.join(os.path.expanduser('~'),'.board') if PORTA==4747 else '')
    if not d: return
    try:
        os.makedirs(d,exist_ok=True); f=os.path.join(d,'hub.json')
        with open(f+'.tmp','w',encoding='utf8') as x: json.dump(dict(pasta=AQUI,python=sys.executable,porta=PORTA),x,ensure_ascii=False)
        os.replace(f+'.tmp',f)
    except OSError: pass
def fecha_respondidos():
    """Itens de antes desta regra: a pessoa já tinha respondido tudo e o hub continuava pedindo."""
    with Trava():
        for b in todos():
            v=b['versoes'][-1]; R=[x['resposta'] for x in partes(b) if x['v']==v['n'] and x.get('resposta')]
            if b['estado']=='usuario' and v.get('nov') and v.get('env') and not v.get('visto') and not b.get('depois') and not falta_enviar(b) and not b.get('espera') and R and not any('?' in r for r in R):  # só a conversa contando o que fez
                v.pop('nov'); v['retorno']=time.strftime('%Y-%m-%d %H:%M',time.localtime(os.path.getmtime(arq(b['id'])))); b['estado']='lido'; grava(b); continue
            if b['estado']=='usuario' and v.get('nov') and not v.get('env') and len(b['versoes'])>1 and not v.get('visto') and not b.get('depois') and not falta_enviar(b) and not b.get('espera') and not any('?' in r for r in R):  # versão nova sem nada a decidir
                v.pop('nov'); v['versao']=True; b['estado']='lido'; grava(b); continue
            if b['estado']=='usuario' and v.get('env') and not v.get('nov') and not falta_enviar(b) and not b.get('espera'):  # enviou com escolha sem marcar e o item voltou a cobrar
                v['retorno']=time.strftime('%Y-%m-%d %H:%M',time.localtime(os.path.getmtime(arq(b['id'])))); b['estado']='lido'; grava(b); continue
            if b['estado']!='usuario' or v.get('nov') or falta_enviar(b) or not resolveu(b): continue
            if any(x['v']==v['n'] and(x in b['geral'] and proprio(x['texto']).strip() or x not in b['geral']) for x in partes(b)): v['nov']=True
            else: b['estado']='lido'
            grava(b)
def servir(a=None):
    if no_ar(): return print('já está no ar',URL)
    if sys.stdout: print(URL,flush=True)
    srv=sobe()
    if not srv: return print('já está no ar' if no_ar() else f'a porta {PORTA} está com outro programa',URL)
    endereco(); fecha_respondidos(); srv.troca=False; threading.Thread(target=vigia,args=(srv,),daemon=True).start(); srv.serve_forever()
    with Trava(): srv.server_close()
    if srv.troca: abre_servidor()  # o código mudou: sobe de novo com o novo
def abre_servidor():
    solto=dict(creationflags=0x00000008|0x00000200) if os.name=='nt' else dict(start_new_session=True)
    subprocess.Popen([sys.executable,os.path.abspath(__file__),'servir'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True,cwd=AQUI,**solto)
def garantir():
    if no_ar(): return
    abre_servidor()
    for _ in range(20):
        time.sleep(.25)
        if no_ar(): return
    print('AVISO: a página não subiu')
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8'); P=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter); S=P.add_subparsers(dest='c',required=True)
    x=S.add_parser('publicar'); x.add_argument('--pasta',required=True); x.add_argument('--chat',required=True); x.add_argument('--titulo',required=True); x.add_argument('arquivos',nargs='+'); x.add_argument('--mensagem',help='o que você escreveria no chat sobre a entrega: texto ou arquivo .md. Aparece no topo do item, com campo para a pessoa responder. Só --trocar dispensa'); x.add_argument('--trocar',action='store_true',help='só visual: refaz a versão atual, se ela ainda não tem comentário'); x.add_argument('--pede-ok',action='store_true',help='espera o ok da pessoa, mesmo sem escolha em aberto'); x.add_argument('--mesmo-item',action='store_true',help='só para peça refeita, que a pessoa precisa aprovar inteira de novo'); x.set_defaults(f=publicar)
    x=S.add_parser('nomear',help='muda o nome e a pasta que aparecem, sem mexer nos itens'); x.add_argument('--chat',required=True); x.add_argument('--nome'); x.add_argument('--pasta'); x.add_argument('--junto',help='mostra os itens dentro de outra conversa'); x.add_argument('--sessao',help='id da conversa no Claude'); x.set_defaults(f=nomear)
    x=S.add_parser('esperar'); x.add_argument('--chat',required=True); x.set_defaults(f=esperar)
    x=S.add_parser('ler'); x.add_argument('--chat',required=True); x.add_argument('--tudo',action='store_true'); x.set_defaults(f=ler)
    x=S.add_parser('responder'); x.add_argument('id'); x.add_argument('respostas',nargs='+'); x.set_defaults(f=responder)
    x=S.add_parser('pedir-ok'); x.add_argument('ids',nargs='+'); x.set_defaults(f=pedir_ok)
    x=S.add_parser('consulta'); x.add_argument('ids',nargs='+'); x.set_defaults(f=consulta)
    x=S.add_parser('apagar'); x.add_argument('ids',nargs='+'); x.add_argument('--mesmo-assim',action='store_true'); x.set_defaults(f=apagar)
    x=S.add_parser('atualizar'); x.set_defaults(f=atualizar)
    x=S.add_parser('servir'); x.set_defaults(f=servir)
    a=P.parse_args()
    try: a.f(a)
    except KeyError as e:
        i=str(e).strip("'\""); sys.exit(f'não existe: {i}. '+('A pessoa apagou este item do hub e ele está na lixeira. Pergunte a ela antes de publicar de novo.' if any((m:=NO_LIXO.fullmatch(n)) and m[1]==i and not m[3] for n in(os.listdir(LIXO) if os.path.isdir(LIXO) else [])) else 'Pode ter sido apagado: confira com a pessoa antes de publicar de novo.'))
