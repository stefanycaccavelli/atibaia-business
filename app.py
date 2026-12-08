import re
import unicodedata
from urllib.parse import urljoin, urlsplit
SITE = "https://www.imoveisatibaiasp.com"

def normal(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto.lower())
                   if unicodedata.category(c) != 'Mn')


def numero(texto):
    # Números em português: 1.500.000,00 e 1,5.
    return float(texto.replace('.', '').replace(',', '.'))


def moeda(v):
    return 'Não informado' if v is None else 'R$ ' + f'{v:,.2f}'.translate(str.maketrans(',.', '.,'))


def link_local(base, href):
    u = urlsplit(urljoin(base, href))
    if u.scheme == 'https' and u.netloc in {'www.imoveisatibaiasp.com', 'imoveisatibaiasp.com'}:
        return u._replace(fragment='').geturl()
    return ''


# Nomes conhecidos e variações de grafia. A busca não exige acentos.
LOCAIS = {
    'Shamballa': r'\b(?:sh|x|ch)ambal{1,2}a\b',
    'Centro': r'\b(?:centro(?: de atibaia)?|regiao central(?: de atibaia)?)\b',
    'Quintas da Boa Vista': r'\bquintas da boa vista\b',
    'Terras de Atibaia': r'\bterras de atibaia\b',
    'Portal Lamis': r'\bportal lamis\b',
    'Bela Atibaia': r'\bbela atibaia\b',
    'Nova Atibaia': r'\bnova atibaia\b',
    'Bonavita': r'\bbona\s?vita\b',
    'Flamboyant': r'\bflamboyant\b',
    'Elementum': r'\belementum\b',
    'Clube da Montanha': r'\bclube da montanha\b',
    'Vila Dom Pedro': r'\bvila dom pedro\b',
    'Três Pistas': r'\btres pistas\b',
    'Jardim dos Pinheiros': r'\bjardim dos pinheiros\b',
    'Vila Giglio': r'\bvila\s+(?:esperia\s+ou\s+)?giglio\b',
    'Jardim do Lago': r'\bjardim do lago\b',
    'Jardim das Flores': r'\bjardim das flores\b',
    'Jardim Maristela': r'\bjardim maristela\b',
    'Greenfield': r'\bgreen\s?field\b',
    'Teriva': r'\bteriva\b',
}


def locais_pedidos(p, catalogo=()):
    # Não presumir uma localização quando o pedido diz apenas condomínio fechado.
    encontrados = []
    nomes = dict(LOCAIS)
    # Aproveita também os nomes de bairros do próprio catálogo importado.
    for imovel in catalogo:
        bairro = str(imovel.get('bairro') or '').strip()
        b = normal(bairro)
        if len(b)<4 or len(b)>80 or b in ('nao informado','atibaia','centro','—'):
            continue
        if any(re.search(pat,b) for pat in LOCAIS.values()):
            continue
        nomes.setdefault(bairro, r'\b'+re.escape(b).replace(r'\ ',r'\s+')+r'\b')
    for nome, padrao in sorted(nomes.items(), key=lambda x:-len(x[0])):
        m = re.search(padrao + r'(?:\s+(iii|ii|iv|i|[1-4])\b)?', p)
        if m:
            sufixo = m.group(1)
            negativo = bool(re.search(r'\b(?:sem|nao quer|nao aceita|exceto)\s+(?:o |a )?(?:(?:condominio|bairro)\s+)?$', p[:m.start()]))
            if sufixo:
                grupos = {'i':'i|1','ii':'ii|2','iii':'iii|3','iv':'iv|4','1':'i|1','2':'ii|2','3':'iii|3','4':'iv|4'}
                padrao += r'\s+(?:' + grupos[sufixo] + r')\b'
                nome += ' ' + sufixo.upper()
            encontrados.append((nome,padrao,negativo))
    # Aceitar também nome novo digitado após "condomínio" ou "bairro".
    for m in re.finditer(r'\b(?:condominio|bairro)\s+(?:(?:fechado|residencial)\s+)?(?:chamado\s+)?([a-z0-9][a-z0-9 \-]*?)(?=\s+(?:com|sem|ate|entre|acima|abaixo|de ate|que|onde|ou|e com|em atibaia|nao|no valor|valor|metragem|na rua|na avenida|na alameda|de \d|por)\b|[,.;!\n]|$)', p):
        nome = m.group(1).strip()
        if nome in {'fechado','residencial','em atibaia','atibaia','de alto padrao','alto padrao','seguro','tranquilo'} or nome.split()[0] in {'com','sem','em','fechado','residencial','de','que','ate','seguro','tranquilo'}:
            continue
        if any(re.search(padrao,nome) for _,padrao in LOCAIS.items()) or any(re.search(padrao,nome) for _,padrao,_ in encontrados):
            continue
        negativo = bool(re.search(r'\b(?:sem|nao quer|nao aceita|exceto)\s+(?:o |a )?$', p[:m.start()]))
        encontrados.append((nome.title(),r'\b'+re.escape(nome).replace(r'\ ',r'\s+')+r'\b',negativo))
    return encontrados



# Regras de intervalos: valores em reais, área construída e terreno independentes.
NUM = r'\d+(?:[.,]\d+)*'
UN = r'(?:milhoes|milhao|mil|k)\b'
M2 = r'(?:m[²2]|metros?\s+quadrados?)\b'
AREA_TIPO = r'(?:de\s+)?(?:area\s+)?(?:construida|construcao|util|terreno)\b'
PREFIXO = r'(?:area\s+construida|area\s+util|area\s+(?:do\s+)?terreno|terreno|metragem|construcao)\s*(?:de\s+|:\s*)?'


def filtros_numericos(p):
    regras=[]; usados=[]
    def ocupado(m): return any(m.start()<b and m.end()>a for a,b in usados)
    def registrar(m,c,lo,hi):
        usados.append(m.span())
        campo={'preco':'Valor','area':'Área construída/útil','terreno':'Terreno'}[c]
        fmt=moeda if c=='preco' else lambda v:f'{v:g} m²'
        label=(f'{fmt(lo)} a {fmt(hi)}' if lo is not None and hi is not None else f'mínimo {fmt(lo)}' if lo is not None else f'máximo {fmt(hi)}')
        regras.append((campo+': '+label,c+'_intervalo',(lo,hi)))
    def monetario(n,u=None):
        # Vírgula decimal; ponto decimal em 1.5 milhão também é aceito.
        v=float(n) if u and re.fullmatch(r'\d+\.\d{1,2}',n) else numero(n)
        return v*(1000000 if u in ('milhao','milhoes') else 1000 if u in ('mil','k') else 1)
    # Áreas primeiro, para que "até 200 m²" nunca vire preço.
    pad=rf'(?P<pre>{PREFIXO})?(?:entre|de)\s+(?P<a>{NUM})\s*(?:{M2})?\s*(?:a|e|até|ate)\s*(?P<b>{NUM})\s*{M2}(?:\s*(?P<tipo>{AREA_TIPO}))?'
    for m in re.finditer(pad,p):
        c='terreno' if 'terreno' in ((m['pre'] or '')+(m['tipo'] or '')) else 'area'
        registrar(m,c,numero(m['a']),numero(m['b']))
    pad=rf'(?P<pre>{PREFIXO})?(?P<op>no maximo|maximo(?: de)?|ate|no minimo|minimo(?: de)?|pelo menos|a partir de|acima de|mais de|abaixo de|menos de)?\s*(?P<n>{NUM})\s*{M2}(?:\s*(?P<tipo>{AREA_TIPO}))?'
    for m in re.finditer(pad,p):
        if ocupado(m): continue
        c='terreno' if 'terreno' in ((m['pre'] or '')+(m['tipo'] or '')) else 'area'
        v=numero(m['n']); maximo=m['op'] in ('no maximo','maximo','maximo de','ate','abaixo de','menos de')
        registrar(m,c,None if maximo else v,v if maximo else None)
    # Faixas monetárias com valores completos ou unidades mil/milhão.
    pad=rf'(?:entre|de)\s+(?P<r1>r\$\s*)?(?P<a>{NUM})\s*(?P<u1>{UN})?\s*(?:a|e|ate)\s*(?P<r2>r\$\s*)?(?P<b>{NUM})\s*(?P<u2>{UN})?'
    for m in re.finditer(pad,p):
        if ocupado(m): continue
        if not (m['r1'] or m['r2'] or m['u1'] or m['u2'] or numero(m['b'])>=1000): continue
        u1=m['u1'] or (m['u2'] if numero(m['a'])<1000 else None)
        u2=m['u2'] or (m['u1'] if numero(m['b'])<1000 else None)
        registrar(m,'preco',monetario(m['a'],u1),monetario(m['b'],u2))
    pad=rf'(?P<op>no maximo|maximo(?: de)?|ate|orcamento(?: de)?|limite(?: de)?|no minimo|minimo(?: de)?|a partir de|acima de|mais de|abaixo de|menos de|valor(?: de)?|preco(?: de)?)\s*(?P<r>r\$\s*)?(?P<n>{NUM})\s*(?P<u>{UN})?'
    for m in re.finditer(pad,p):
        if ocupado(m): continue
        if not (m['r'] or m['u'] or numero(m['n'])>=1000): continue
        v=monetario(m['n'],m['u']); minimo=m['op'] in ('no minimo','minimo','minimo de','a partir de','acima de','mais de')
        registrar(m,'preco',v if minimo else None,None if minimo else v)
    # Valor isolado com R$ ou unidade monetária é tratado como teto.
    for m in re.finditer(rf'(?:(?P<r>r\$)\s*)?(?P<n>{NUM})\s*(?P<u>{UN})?',p):
        if ocupado(m) or not (m['r'] or m['u']): continue
        registrar(m,'preco',None,monetario(m['n'],m['u']))
    return regras


VIA = r'(?:rua|avenida|av\.?|alameda|travessa|estrada|rodovia|logradouro|r\.)'

def enderecos_pedidos(p):
    pad=rf'\b(?P<via>{VIA})\s+(?P<nome>[a-z0-9][a-z0-9 .-]*?)(?=\s+(?:com|sem|ate|entre|acima|abaixo|no bairro|em atibaia|no valor|de ate|por ate|valor|e com)\b|[,;!\n]|$)'
    out=[]
    for m in re.finditer(pad,p):
        via={'av.':'avenida','av':'avenida','r.':'rua'}.get(m['via'],m['via'])
        nome=(via+' '+m['nome']).strip(' .')
        # Apenas o logradouro; número explícito pode ser informado junto ao nome.
        out.append(nome)
    return out


def normal_endereco(s):
    s=normal(s or '')
    s=re.sub(r'\bav\.?\s+','avenida ',s)
    s=re.sub(r'\br\.\s+','rua ',s)
    s=re.sub(r'\b(?:n[º°o]|numero)\.?\s*','',s)
    return ' '.join(s.split())


def endereco_publicado(imovel):
    if imovel.get('endereco'): return imovel['endereco']
    texto=imovel.get('texto','')
    cab=texto.split('Descrição do Imóvel',1)[0]
    # Só campos explicitamente identificados como endereço do imóvel.
    m=re.search(r'(?:^|\n)\s*(?:endere[cç]o(?:\s+do\s+im[oó]vel)?|logradouro)\s*:\s*([^\n]+)',cab,re.I)
    if m and re.search(r'\b'+VIA+r'\s+',normal(m.group(1))): return m.group(1).strip()
    # Descrição pode dizer explicitamente "localizado na Rua ...".
    desc=texto.split('Descrição do Imóvel',1)[-1]
    m=re.search(r'\b(?:localizad[oa]\s+(?:na|no|em)|situad[oa]\s+(?:na|no|em)|endere[cç]o\s*:)\s*('+VIA+r'\s+[^\n;,!.]+)',desc,re.I)
    return m.group(1).strip() if m else ''


def interpretar(pedido, catalogo=()):
    p = normal(pedido)
    p = re.sub(r'\b(?:sh|x|ch)ambal{1,2}a\b','shamballa',p)
    p = re.sub(r'\b(?:tres|3)\s+(?:dorms?\.?|dts?\.?)\b','3 dormitorios',p)
    for palavra, n in {"um":1,"uma":1,"dois":2,"duas":2,"tres":3,"quatro":4,"cinco":5,"seis":6,"sete":7,"oito":8}.items():
        p = re.sub(r"\b"+palavra+r"(?=\s+(?:quartos?|dormitorios?|suites?)\b)",str(n),p)
    # Números escritos por extenso antes de unidades monetárias.
    for palavra, n in {"um":1,"uma":1,"dois":2,"duas":2,"tres":3,"quatro":4,"cinco":5,"seis":6,"sete":7,"oito":8,"nove":9,"dez":10,"cem":100,"duzentos":200,"trezentos":300,"quatrocentos":400,"quinhentos":500,"seiscentos":600,"setecentos":700,"oitocentos":800,"novecentos":900}.items():
        p = re.sub(r"\b"+palavra+r"(?=\s+(?:milhao|milhoes|mil)\b)",str(n),p)
    regras = []
    def adicionar(nome, campo, valor):
        regras.append((nome, campo, valor))
    # A finalidade é venda por padrão; locação quando explicitamente pedida.
    aluguel = bool(re.search(r'\b(alugar|aluguel|locacao|locar)\b', p))
    adicionar('Locação' if aluguel else 'Venda (padrão)', 'finalidade', 'locacao' if aluguel else 'venda')
    tipos = [t for t in ('casa','sobrado','apartamento','chacara','terreno') if re.search(r'\b'+t+r's?\b',p) and not re.search(r'(?:nao quer|sem|nao aceita)\s+(?:um |uma )?'+t,p)]
    numericos=filtros_numericos(p)
    if 'terreno' in tipos and len(tipos)>1 and any(c=='terreno_intervalo' for _,c,_ in numericos) and not re.search(r'\bou\s+(?:um\s+)?terreno\b|\bterreno\s+ou\b',p):
        tipos.remove('terreno')
    if tipos:
        adicionar('Tipo: '+ ' ou '.join(tipos), 'tipo', tipos)
    regras.extend(numericos)
    for campo, expr, label in [('quartos',r'(?:quartos?|dormitorios?)','dormitórios'),('suites',r'suites?','suítes')]:
        m=re.search(r'\b(\d+)\s*'+expr,p)
        if m:
            adicionar(f'Mínimo {m.group(1)} {label}',campo,int(m.group(1)))
    if not any(c=='suites' for _,c,_ in regras) and re.search(r'\bsuites?\b',p) and not re.search(r'\b(?:sem|nao quer|nao precisa de)\s+(?:uma?\s+)?suites?\b',p):
        adicionar('Mínimo 1 suíte','suites',1)
    if not any(c=='area_intervalo' for _,c,_ in regras) and re.search(r'\b(?:casa|sobrado)\s+(?:grande|ampl[oa]|espacos[oa])\b',p):
        adicionar('Casa grande: mínimo 200 m² (convenção)','area_intervalo',(200,None))
    for nome in enderecos_pedidos(p):
        adicionar('Endereço obrigatório: '+nome,'endereco',nome)
    ref = re.search(r'\b(?:ref(?:erencia)?\.?|codigo)\s*[:#]?\s*(\d+[a-z0-9-]*)\b',p)
    if ref:
        adicionar('Referência: '+ref.group(1),'referencia',ref.group(1))
    if re.search(r'\bcondominio\b|\bshambal{1,2}a\b',p):
        adicionar('Em condomínio','condominio',True)
    for palavra, padrao in [('piscina',r'\bpiscina\b'),('gourmet',r'\bgourmet\b'),('quintal',r'\bquintal\b'),('térrea',r'\bterrea\b'),('financiamento',r'\bfinanciamento\b'),('sala',r'\bsalas?\b'),('cozinha',r'\bcozinhas?\b'),('quarto',r'\b(?:quarto|dormitorio|suite)s?\b')]:
        if re.search(padrao,p):
            neg = bool(re.search(r'\b(?:sem|nao quer|nao precisa de)\s+(?:uma?\s+)?'+padrao,p))
            if 'nao precisa de '+normal(palavra) in p:
                continue
            adicionar(('Sem ' if neg else 'Com ')+palavra,'texto_neg' if neg else 'texto',padrao)
    if re.search(r'\bnao (?:quer|aceita)\s+(?:um\s+)?sobrado\b|\bsem sobrado\b',p):
        adicionar('Não quer sobrado','texto_neg',r'\bsobrado\b')
    locais = locais_pedidos(p, catalogo)
    positivos = [(n,pat) for n,pat,neg in locais if not neg]
    if positivos and any(n.startswith('Shamballa') for n,_ in positivos) and not any(c=='condominio' for _,c,_ in regras):
        adicionar('Em condomínio','condominio',True)
    if positivos:
        # Vários locais só são tratados como alternativas quando o pedido usa 'ou'.
        if re.search(r'\bou\b', p) and len(positivos)>1:
            adicionar('Local: '+' ou '.join(n for n,_ in positivos), 'local', [pat for _,pat in positivos])
        else:
            for n,pat in positivos:
                adicionar('Local obrigatório: '+n, 'local', [pat])
    for n,pat,neg in locais:
        if neg:
            adicionar('Excluir local: '+n,'local_neg',[pat])
    for cidade in ['atibaia','bom jesus dos perdoes','mairipora','jarinu','braganca paulista']:
        if re.search(r'\b'+cidade+r'\b',p):
            adicionar('Cidade: '+cidade,'cidade',cidade)
    return regras


def avaliar(imovel, regras):
    t=normal(imovel['texto']); titulo=normal(imovel['titulo']); cab=t.split('descricao do imovel',1)[0]
    desc=t.split('descricao do imovel',1)[-1]
    privado=re.split(r'\n(?:infraestrutura (?:do|de) condominio|lazer do condominio|condominio\s*\n|proximidades)',desc,maxsplit=1)[0]
    ok=[]; falta=[]; excluido=False
    for label,campo,valor in regras:
        if campo=='finalidade':
            bate=valor in titulo or (valor=='locacao' and 'aluguel' in titulo)
            if not bate: excluido=True
        elif campo=='tipo':
            bate=any(re.search(r'\b'+x+r'\b',titulo) or (x=='casa' and 'sobrado' in titulo) for x in valor)
            if not bate: excluido=True
        elif campo.endswith('_intervalo'):
            chave=campo.removesuffix('_intervalo'); v=imovel.get(chave); lo,hi=valor
            bate=v is not None and (lo is None or v>=lo) and (hi is None or v<=hi)
            if v is not None and not bate: excluido=True
        elif campo=='referencia':
            bate=normal(str(imovel.get('ref','')))==valor
            if not bate: excluido=True
        elif campo=='endereco':
            endereco=normal_endereco(endereco_publicado(imovel)); alvo=normal_endereco(valor)
            bate=bool(endereco and re.search(r'(?<!\w)'+re.escape(alvo)+r'(?!\w)',endereco))
            if endereco and not bate: excluido=True
        elif campo in ('preco','quartos','suites','area','terreno'):
            v=imovel.get(campo); bate=v is not None and (v<=valor if campo=='preco' else v>=valor)
            if campo=='preco' and v is not None and not bate: excluido=True
        elif campo=='condominio':
            bate=bool(re.search(r'\b(?:casa|sobrado|chacara|terreno|imovel|apartamento)\s+(?:em|de)\s+condominio\b',titulo) or re.search(r'em condominio\s*:\s*sim|\b(?:localizad[oa]|situad[oa])\s+(?:em|no|na)\s+condominio\b|\bcondominio fechado\b',cab+' '+privado))
            if re.search(r'em condominio\s*:\s*nao|\bfora de condominio\b|\bnao (?:fica|esta|e) em condominio\b',cab+' '+privado):
                bate=False; excluido=True
        elif campo in ('local','local_neg'):
            alvo = cab+' '+privado+' '+normal(imovel.get('bairro',''))
            # Menções apenas a proximidade não comprovam o condomínio.
            alvo = re.sub(r'(?:proxim[oa]s? (?:ao|a|do|da)|perto (?:do|da)|vizinh[oa] (?:ao|do|da)|ao lado (?:do|da))[^\n.;]*', '', alvo)
            def bate_local(pat):
                if pat == LOCAIS['Centro']:
                    bairro = normal(imovel.get('bairro','')).strip()
                    if re.fullmatch(r'(?:centro(?: de atibaia)?|regiao central(?: de atibaia)?)',bairro): return True
                    if bairro and bairro not in ('nao informado','—','-'): return False
                    return bool(re.search(r'\b(?:localizad[oa]|situad[oa]|imovel)\s+(?:no|na|em)\s+(?:centro|regiao central)\b',privado))
                return bool(re.search(pat,alvo))
            encontrado = any(bate_local(pat) for pat in valor)
            bate = encontrado if campo=='local' else not encontrado
            if not bate: excluido=True
        elif campo=='cidade':
            bate=bool(re.search(r'\b'+re.escape(valor)+r'\b',titulo))
            if not bate: excluido=True
        elif campo=='texto_neg':
            # Ausência de uma palavra não prova ausência da característica.
            bate=False
            if re.search(valor,titulo+' '+privado): excluido=True
        else:
            alvo=privado if 'piscina' in valor else cab+' '+privado
            bate=bool(re.search(valor,alvo))
            if 'quarto' in valor and 'dormitorio' in valor:
                bate=bate or (imovel.get('quartos') or 0)>0 or (imovel.get('suites') or 0)>0
            if 'terrea' in valor and re.search(r'\bsobrado\b|\b(?:dois|2) pavimentos\b',titulo+' '+privado):
                bate=False
                excluido=True
            if 'piscina' in valor and re.search(r'sem piscina|espaco para piscina|possibilidade de (?:construir )?piscina|piscina (?:coletiva|do condominio)',alvo): bate=False
            if 'financiamento' in valor:
                bate=bool(re.search(r'aceita financiamento|apta? (?:a|para) financiamento|permite financiamento',privado)) and not bool(re.search(r'nao aceita financiamento',privado))
        (ok if bate else falta).append(label)
    return ok,falta,excluido



import json
import math
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET


def foto_segura(url):
    if not isinstance(url,str): return ''
    u=urlsplit(url.strip())
    host=u.hostname or ''
    if u.scheme=='https' and not u.username and not u.password and (host in ('imoveisatibaiasp.com','www.imoveisatibaiasp.com','cdn-imobibrasil.com.br') or host.endswith('.cdn-imobibrasil.com.br')):
        return u.geturl()
    return ''


def numero_xml(s):
    s=s.strip()
    if not s: return None
    try:
        v=numero(s) if ',' in s else float(s)
        return v if math.isfinite(v) and v>=0 else None
    except ValueError: return None


def ler_xml(conteudo):
    raiz=ET.fromstring(conteudo)
    if raiz.tag!='imobibrasil': raise ValueError('Formato XML diferente do padrão ImobiBrasil.')
    dados=[]; vistos=set(); datas=[]
    for item in raiz.findall('imovel'):
        def campo(n): return (item.findtext(n) or '').strip()
        # Somente imóveis expressamente disponíveis no feed escolhido para publicação.
        if normal(campo('imovel_situacao')) not in ('disponivel','ativo'): continue
        url=link_local(SITE,campo('url'))
        if not url or not re.match(r'/imovel/\d+(?:/|$)',urlsplit(url).path): continue
        chave=urlsplit(url).path.split('/')[2]
        if chave in vistos: continue
        tipo=campo('tipoimovel'); subtipo=campo('subtipoimovel'); transacao=campo('transacao')
        if not tipo or not transacao: continue
        vistos.add(chave)
        bairro=campo('endereco_bairro'); cond=campo('endereco_nome_condominio')
        titulo=f'{tipo} {subtipo} para {transacao}, {campo("endereco_cidade")} / {campo("endereco_estado")}'.strip()
        if subtipo and normal(subtipo).startswith(normal(tipo)): titulo=f'{subtipo} para {transacao}, {campo("endereco_cidade")} / {campo("endereco_estado")}'
        if normal(campo('em_condominio'))=='sim' and 'condominio' not in normal(titulo): titulo=f'{tipo} em Condomínio ({subtipo}) para {transacao}, {campo("endereco_cidade")} / {campo("endereco_estado")}'
        desc=BeautifulSoup(campo('descricao'),'html.parser').get_text('\n',strip=True)
        caracteristicas='\n'.join(BeautifulSoup(x.text or '','html.parser').get_text(' ',strip=True) for x in item.findall('caracteristicas/caracteristica'))
        financ=normal(campo('aceitafinanciamento'))
        texto='\n'.join([titulo, 'Bairro: '+bairro, 'Condomínio: '+cond, 'Em condomínio: '+campo('em_condominio'), 'Descrição do Imóvel',desc,caracteristicas, 'Aceita financiamento' if financ=='sim' else 'Não aceita financiamento' if financ=='nao' else ''])
        fotos=item.findall('fotos/foto')
        fotos=sorted(fotos,key=lambda x: (normal((x.findtext('foto_principal') or '').strip())!='sim',numero_xml(x.findtext('foto_ordem') or '') or 9999))
        foto=next((u for f in fotos if (u:=foto_segura((f.findtext('foto_url') or '').strip()))),'')
        # Não importar proprietário, corretor, telefone, e-mail, número da casa ou endereço privado.
        dados.append(dict(url=url,titulo=titulo,ref=campo('ref') or '—',bairro=bairro or cond or 'Não informado',texto=texto,foto=foto,preco=numero_xml(campo('valor')) or None,area=numero_xml(campo('area_construida')) or numero_xml(campo('area_privativa')) or None,terreno=numero_xml(campo('area_terreno')) or None,quartos=numero_xml(campo('dormitorios')),suites=numero_xml(campo('suites'))))
        if campo('data'): datas.append(campo('data'))
    if not dados and raiz.findall('imovel') and not any(normal((i.findtext('imovel_situacao') or '').strip()) in ('vendido','alugado','indisponivel','inativo','reservado') for i in raiz.findall('imovel')):
        raise ValueError('Nenhum anúncio reconhecido; confira o formato e o domínio do XML.')
    return dados,{'data':datas[0] if datas else 'não informada','consulta':datetime.now(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y %H:%M'),'fonte':'XML ImobiBrasil'}


def extrair_foto(html,url):
    soup=BeautifulSoup(html,'html.parser')
    # O catálogo apresenta fotos identificadas como "... - foto 1".
    for img in soup.find_all('img'):
        if not re.search(r'\bfoto\s*1\b',normal(str(img.get('alt','')))): continue
        for attr in ('data-src','data-lazy','data-original','src'):
            v=img.get(attr)
            if v and (u:=foto_segura(urljoin(url,v))): return u
        for a in img.parents:
            if a.name=='a':
                u=foto_segura(urljoin(url,a.get('href','')))
                if u: return u
                break
    # Não escolher logo ou foto de imóvel relacionado por aproximação.
    return ''


import streamlit as st

@st.cache_data(ttl=3600,show_spinner=False)
def consultar_xml(url):
    if urlsplit(url).scheme!='https': raise ValueError('Use uma URL HTTPS.')
    # URL configurada pelo administrador em Secrets, nunca pelo visitante.
    with requests.get(url,timeout=(5,20),stream=True,allow_redirects=False) as r:
        if r.status_code!=200: raise ValueError('Feed indisponível.')
        partes=[]; total=0
        for bloco in r.iter_content(chunk_size=65536):
            total+=len(bloco)
            if total>25*1024*1024: raise ValueError('Feed excede o limite de leitura.')
            partes.append(bloco)
    return ler_xml(b''.join(partes))


AGENTE='AtibaiaBusinessBusca/2.1'
@st.cache_data(ttl=3600,show_spinner=False)
def regras_robots():
    try:
        r=requests.get(SITE+'/robots.txt',headers={'User-Agent':AGENTE},timeout=5,allow_redirects=False)
        if r.status_code==404: return ''
        if r.status_code==200: return r.text
    except requests.RequestException: pass
    return None

@st.cache_data(ttl=86400,show_spinner=False,max_entries=2000)
def foto_publica(url):
    if not link_local(SITE,url): return ''
    robots=regras_robots()
    if robots is None: return ''
    rp=RobotFileParser(); rp.parse(robots.splitlines())
    if not rp.can_fetch(AGENTE,url): return ''
    try:
        r=requests.get(url,headers={'User-Agent':AGENTE},timeout=5,allow_redirects=False)
        if r.status_code==200: return extrair_foto(r.content,url)
    except requests.RequestException: pass
    return ''

st.set_page_config(page_title="Busca Rápida | Atibaia Business", page_icon="🏡", layout="centered")
st.markdown("""<style>
.stApp {background:#F3F0EA;color:#20201F;}
.block-container {max-width:780px;padding-top:4rem;}
.brand {background:#20201F;color:#D9BE92;padding:1.5rem;border-radius:14px;text-align:center;}
.brand h1 {color:#D9BE92;font-size:clamp(1.5rem,5vw,2.4rem);margin:0;padding:0;}
.brand p {color:#fff;margin:.4rem 0;}
.stApp h2,.stApp h3,.stApp label {color:#20201F;}
.stApp [data-testid="stMarkdownContainer"] a {color:#6B4C26;}
.stButton button,.stFormSubmitButton button {background:#20201F;color:white;border:1px solid #20201F;}
.stTextArea textarea {background:#fff;color:#20201F;}
</style><div class="brand"><h1>ATIBAIA BUSINESS</h1><p>Busca rápida de imóveis</p><p>Stefany Caccavelli | CRECI 231767</p></div>""", unsafe_allow_html=True)
st.link_button("Fale com a Steh pelo WhatsApp", "https://wa.me/5511914053733", use_container_width=True)
st.subheader("Encontre seu próximo lar")
st.write("Descreva o imóvel que procura. Ex.: casa com piscina até 900 mil, Shamballa ou chácara em Atibaia.")

@st.cache_data(ttl=300, show_spinner=False)
def carregar_catalogo(conteudo):
    obj=json.loads(conteudo)
    if not isinstance(obj,dict) or not isinstance(obj.get('dados'),list):
        raise ValueError('Formato do catálogo inválido.')
    dados=[]
    for p in obj['dados']:
        if not isinstance(p,dict): continue
        u=link_local(SITE,p.get('url',''))
        if not u or not re.match(r'/imovel/\d+(?:/|$)',urlsplit(u).path): continue
        if not isinstance(p.get('texto'),str) or not isinstance(p.get('titulo'),str): continue
        p=dict(p,url=u)
        for campo in ('preco','area','terreno','quartos','suites'):
            v=p.get(campo)
            p[campo]=v if isinstance(v,(int,float)) and not isinstance(v,bool) else None
        for campo in ('bairro','ref'):
            p[campo]=str(p.get(campo) or 'Não informado')
        dados.append(p)
    return dados,obj.get('meta',{})

try:
    dados,meta=carregar_catalogo(Path(__file__).with_name('catalogo_local.json').read_text(encoding='utf-8'))
except (OSError, ValueError, TypeError):
    dados,meta=[],{}

# Após configurar o XML, usar a fonte oficial em vez de misturar com anúncios antigos.
try:
    xml_url=str(st.secrets.get('IMOBI_XML_URL','')).strip()
except Exception:
    xml_url=''
if xml_url:
    try:
        dados,meta=consultar_xml(xml_url)
    except Exception:
        # Não divulgar a URL privada, nem apresentar dados antigos como atualizados.
        dados,meta=[],{}
        st.warning('Catálogo oficial temporariamente indisponível. Consulte a corretora.')

with st.form('pesquisa'):
    pedido=st.text_area('Qual imóvel você procura?',placeholder='Casa térrea no Centro com 3 quartos...',height=120,max_chars=1200)
    buscar=st.form_submit_button('Buscar imóveis',use_container_width=True)

if buscar:
    st.session_state['pedido_ativo']=pedido
    st.session_state['pagina_exatos']=1
    st.session_state['pagina_parecidos']=1
if not dados:
    st.info('Nenhum anúncio disponível nesta consulta. Consulte os imóveis no site oficial ou fale com a corretora.')
elif 'pedido_ativo' in st.session_state:
    pedido=st.session_state['pedido_ativo']
    if not pedido.strip():
        st.warning('Digite uma descrição do imóvel.')
    else:
        regras=interpretar(pedido,dados)
        if len(regras)==1 and not re.search(r'\b(?:imovel|imoveis|venda|comprar|aluguel|locacao|alugar|locar)\b',normal(pedido)):
            st.warning('Não reconheci critérios específicos. Tente informar bairro, tipo, preço ou características.')
        else:
            st.caption('Critérios identificados: '+' • '.join(r[0] for r in regras))
            st.caption('Busca por regras; confirme se os critérios acima refletem seu pedido.')
            resultados=[]
            for imovel in dados:
                ok,falta,excluido=avaliar(imovel,regras)
                if not excluido: resultados.append((imovel,falta))
            resultados.sort(key=lambda r:(len(r[1]),r[0]['preco'] if r[0]['preco'] is not None else float('inf')))
            exatos=[r for r in resultados if not r[1]]
            parecidos=[r for r in resultados if r[1]]
            def exibir(itens, chave):
                por_pagina=6
                total_paginas=max(1,(len(itens)+por_pagina-1)//por_pagina)
                pagina=st.number_input('Página de resultados',min_value=1,max_value=total_paginas,value=1,step=1,key='pagina_'+chave) if total_paginas>1 else 1
                for p,falta in itens[(pagina-1)*por_pagina:pagina*por_pagina]:
                    with st.container(border=True):
                        foto=foto_segura(p.get('foto',''))
                        # Na fase provisória, carregar fotos públicas sob demanda, evitando atrasar a pesquisa.
                        if not foto and not xml_url and st.session_state.get('mostrar_fotos',False):
                            foto=foto_publica(p['url'])
                        if foto: st.image(foto,use_container_width=True)
                        else: st.caption('Foto disponível no anúncio completo.')
                        st.write(p['titulo'])
                        st.subheader(moeda(p['preco']))
                        st.write(f"Ref. {p['ref']} • {p['bairro']}")
                        campos=[f'{p[k]:g} {label}' for k,label in [('quartos','dorm.'),('suites','suítes'),('area','m² construídos/úteis'),('terreno','m² de terreno')] if p.get(k) is not None]
                        if campos: st.caption(' • '.join(campos))
                        if falta: st.warning('A confirmar ou divergente: '+', '.join(falta))
                        st.link_button('Ver anúncio completo',p['url'],use_container_width=True)
                        mensagem='Olá, Steh! Tenho interesse no imóvel ref. '+p['ref']+'. '+p['url']
                        st.link_button('Consultar pelo WhatsApp','https://wa.me/5511914053733?text='+quote(mensagem),use_container_width=True)
                st.caption(f'Página {pagina} de {total_paginas}')
            if not xml_url: st.checkbox('Carregar fotos públicas nesta pesquisa', key='mostrar_fotos', help='Pode demorar na primeira consulta. Fotos serão automáticas quando o XML estiver conectado.')
            st.subheader(f'Imóveis compatíveis ({len(exatos)})')
            if exatos: exibir(exatos,'exatos')
            else: st.info('Nenhuma correspondência completa entre os critérios reconhecidos.')
            if parecidos:
                if st.checkbox(f'Exibir imóveis semelhantes / a confirmar ({len(parecidos)})',key='ver_parecidos'):
                    exibir(parecidos,'parecidos')
            if exatos:
                selecao='\n\n'.join(f"Ref. {p['ref']} | {moeda(p['preco'])}\n{p['url']}" for p,_ in exatos)
                st.text_area('Links para copiar e compartilhar',selecao,height=150)
if dados:
    st.caption(f"Catálogo: {len(dados)} imóveis • Atualização: {meta.get('data','não informada')}. "+('Importação parcial. ' if meta.get('parcial') else '')+('Fonte oficial XML • Consulta: '+meta.get('consulta','')+'. ' if xml_url else 'Cópia local, sem sincronização automática. ')+'Valores e disponibilidade sujeitos a confirmação.')
st.divider()
st.write('Precisa de ajuda personalizada?')
st.link_button('WhatsApp • (11) 91405-3733','https://wa.me/5511914053733',use_container_width=True)
a,b=st.columns(2)
a.link_button('Instagram','https://www.instagram.com/stefanycaccavelli/',use_container_width=True)
b.link_button('Site oficial',SITE,use_container_width=True)
st.caption('Atibaia Business • www.imoveisatibaiasp.com • CRECI 231767')
