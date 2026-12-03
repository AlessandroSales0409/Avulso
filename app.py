"""app.py — API Flask da Avulso: CRUD com banco Neon (PostgreSQL) + chat com o Gemini.

[Site no navegador] --fetch--> [ESTE SERVIDOR FLASK] --SQL--> [Neon]
                                                    --SDK--> [Gemini]
"""

import os
import re
import secrets
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg2.errors
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException

import auth
import db
from persona import CONHECIMENTO, PERSONA, REGRAS

load_dotenv()

PASTA_PUBLIC = Path(__file__).parent / "public"
MODELO = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# static_url_path="" entrega o site (pasta public) na raiz: /css/style.css, /js/script.js...
app = Flask(__name__, static_folder=str(PASTA_PUBLIC), static_url_path="")


# Datas viram texto ISO (2026-12-01T10:00:00+00:00), que o JavaScript entende.
class JSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        if isinstance(o, Decimal):
            return float(o)
        return DefaultJSONProvider.default(o)


app.json = JSONProvider(app)
app.json.ensure_ascii = False

app.before_request(auth.carregar_usuario)  # descobre quem está logado (g.usuario)

# ---------- AUXILIARES ----------
STATUS_VALIDOS = ["novo", "em_preparo", "enviado", "entregue", "cancelado"]
COLUNAS_PEDIDO = "id, codigo, usuario_id, produto_id, nome, email, telefone, pedido, status, criado_em"
COLUNAS_PRODUTO = "id, nome, descricao, preco::float8 AS preco, imagem, ativo"


def corpo():
    return request.get_json(silent=True) or {}


def texto(valor):
    return valor.strip() if isinstance(valor, str) else ""


def email_valido(email):
    return re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) is not None


def gerar_codigo():
    """Código fácil de ler, tipo AV-7K3F9Q."""
    letras = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "AV-" + "".join(secrets.choice(letras) for _ in range(6))


def salvar_pedido(nome, pedido, email="", telefone="", usuario_id=None, produto_id=None):
    """CREATE do pedido: usado pelo formulário, pelo Kai e pela conta do cliente."""
    for _ in range(5):
        try:
            novo = db.um(
                f"""INSERT INTO pedidos (codigo, usuario_id, produto_id, nome, email, telefone, pedido)
                    VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {COLUNAS_PEDIDO}""",
                (gerar_codigo(), usuario_id, produto_id, nome, email, telefone, pedido),
            )
            print("📥 NOVO PEDIDO:", novo["codigo"], "-", nome)
            return novo
        except psycopg2.errors.UniqueViolation:
            continue  # código repetido: sorteia outro
    raise RuntimeError("Não foi possível gerar o código do pedido.")


def validar_produto(dados):
    nome = texto(dados.get("nome"))
    descricao = texto(dados.get("descricao"))
    imagem = texto(dados.get("imagem"))
    try:
        preco = float(str(dados.get("preco")).replace(",", "."))
    except ValueError:
        preco = -1
    if not nome or len(nome) > 100:
        return None, "Informe um nome (até 100 caracteres)."
    if preco < 0 or preco != preco:
        return None, "Preço inválido."
    if imagem and not re.fullmatch(r"(img/[\w.\-]+|https?://\S+)", imagem):
        return None, "Imagem deve ser algo como img/camiseta.jpg ou um link https://..."
    return {"nome": nome, "descricao": descricao, "preco": preco, "imagem": imagem, "ativo": dados.get("ativo") is not False}, None


def erro(mensagem, codigo):
    return jsonify(erro=mensagem), codigo


# ---------- SITE ----------
@app.get("/")
def pagina_inicial():
    return send_from_directory(PASTA_PUBLIC, "index.html")


# ---------- AUTENTICAÇÃO ----------
@app.post("/api/auth/cadastro")
def cadastro():
    d = corpo()
    nome, email = texto(d.get("nome")), texto(d.get("email")).lower()
    senha = d.get("senha") if isinstance(d.get("senha"), str) else ""

    if not nome or len(nome) > 100:
        return erro("Informe seu nome.", 400)
    if not email_valido(email) or len(email) > 150:
        return erro("E-mail inválido.", 400)
    if len(senha) < 6:
        return erro("A senha precisa ter pelo menos 6 caracteres.", 400)

    try:
        usuario = db.um(
            "INSERT INTO usuarios (nome, email, senha_hash) VALUES (%s, %s, %s) RETURNING id, nome, email, papel",
            (nome, email, auth.hash_senha(senha)),
        )
    except psycopg2.errors.UniqueViolation:
        return erro("Já existe uma conta com esse e-mail.", 409)

    resposta = jsonify(usuario=usuario)
    resposta.status_code = 201
    auth.criar_sessao(resposta, usuario["id"])
    return resposta


@app.post("/api/auth/login")
def login():
    d = corpo()
    email = texto(d.get("email")).lower()
    senha = d.get("senha") if isinstance(d.get("senha"), str) else ""

    usuario = db.um("SELECT id, nome, email, papel, senha_hash FROM usuarios WHERE email = %s", (email,))
    if not usuario or not auth.conferir_senha(senha, usuario["senha_hash"]):
        return erro("E-mail ou senha incorretos.", 401)

    usuario.pop("senha_hash")
    resposta = jsonify(usuario=usuario)
    auth.criar_sessao(resposta, usuario["id"])
    return resposta


@app.post("/api/auth/logout")
def logout():
    resposta = jsonify(ok=True)
    auth.encerrar_sessao(resposta)
    return resposta


@app.get("/api/auth/eu")
def quem_sou_eu():
    return jsonify(usuario=g.usuario)


# ---------- PRODUTOS ----------
@app.get("/api/produtos")  # READ público: só os ativos
def listar_produtos():
    return jsonify(db.todos(f"SELECT {COLUNAS_PRODUTO} FROM produtos WHERE ativo ORDER BY id"))


@app.get("/api/admin/produtos")  # READ do admin: todos
@auth.exige_admin
def admin_listar_produtos():
    return jsonify(db.todos(f"SELECT {COLUNAS_PRODUTO} FROM produtos ORDER BY id"))


@app.post("/api/admin/produtos")  # CREATE
@auth.exige_admin
def admin_criar_produto():
    p, msg = validar_produto(corpo())
    if msg:
        return erro(msg, 400)
    novo = db.um(
        f"""INSERT INTO produtos (nome, descricao, preco, imagem, ativo) VALUES (%s, %s, %s, %s, %s)
            RETURNING {COLUNAS_PRODUTO}""",
        (p["nome"], p["descricao"], p["preco"], p["imagem"], p["ativo"]),
    )
    return jsonify(novo), 201


@app.put("/api/admin/produtos/<int:id>")  # UPDATE
@auth.exige_admin
def admin_editar_produto(id):
    p, msg = validar_produto(corpo())
    if msg:
        return erro(msg, 400)
    produto = db.um(
        f"""UPDATE produtos SET nome = %s, descricao = %s, preco = %s, imagem = %s, ativo = %s
             WHERE id = %s RETURNING {COLUNAS_PRODUTO}""",
        (p["nome"], p["descricao"], p["preco"], p["imagem"], p["ativo"], id),
    )
    if not produto:
        return erro("Produto não encontrado.", 404)
    return jsonify(produto)


@app.delete("/api/admin/produtos/<int:id>")  # DELETE (pedidos antigos só perdem o vínculo)
@auth.exige_admin
def admin_excluir_produto(id):
    if db.executar("DELETE FROM produtos WHERE id = %s", (id,)) == 0:
        return erro("Produto não encontrado.", 404)
    return jsonify(ok=True)


# ---------- PEDIDOS (cliente) ----------
@app.post("/api/pedidos")  # CREATE: formulário do site, com ou sem login
def criar_pedido():
    d = corpo()
    usuario = g.usuario or {}
    nome = texto(d.get("nome")) or usuario.get("nome", "")
    email = texto(d.get("email")) or usuario.get("email", "")
    telefone = texto(d.get("telefone"))
    pedido = texto(d.get("pedido"))

    if not nome or not pedido:
        return erro("Dados incompletos.", 400)
    if len(nome) > 100 or len(email) > 150 or len(telefone) > 30 or len(pedido) > 1000:
        return erro("Algum campo está grande demais.", 400)

    try:
        produto_id = int(d.get("produto_id"))
    except (TypeError, ValueError):
        produto_id = None
    if produto_id is not None and not db.um("SELECT 1 AS ok FROM produtos WHERE id = %s", (produto_id,)):
        produto_id = None

    novo = salvar_pedido(nome, pedido, email, telefone, usuario.get("id"), produto_id)
    return jsonify(codigo=novo["codigo"]), 201


@app.get("/api/meus-pedidos")  # READ: só os pedidos da conta logada
@auth.exige_login
def meus_pedidos():
    return jsonify(
        db.todos(f"SELECT {COLUNAS_PEDIDO} FROM pedidos WHERE usuario_id = %s ORDER BY criado_em DESC", (g.usuario["id"],))
    )


@app.put("/api/meus-pedidos/<int:id>")  # UPDATE: o cliente edita enquanto o pedido está "novo"
@auth.exige_login
def editar_meu_pedido(id):
    pedido = texto(corpo().get("pedido"))
    if not pedido or len(pedido) > 1000:
        return erro("Escreva o pedido (até 1000 caracteres).", 400)
    atualizado = db.um(
        f"""UPDATE pedidos SET pedido = %s
             WHERE id = %s AND usuario_id = %s AND status = 'novo' RETURNING {COLUNAS_PEDIDO}""",
        (pedido, id, g.usuario["id"]),
    )
    if not atualizado:
        return erro("Pedido não encontrado ou já em andamento.", 404)
    return jsonify(atualizado)


@app.delete("/api/meus-pedidos/<int:id>")  # "Excluir" do cliente = cancelar (fica no histórico da loja)
@auth.exige_login
def cancelar_meu_pedido(id):
    cancelado = db.um(
        f"""UPDATE pedidos SET status = 'cancelado'
             WHERE id = %s AND usuario_id = %s AND status = 'novo' RETURNING {COLUNAS_PEDIDO}""",
        (id, g.usuario["id"]),
    )
    if not cancelado:
        return erro("Pedido não encontrado ou já em andamento.", 404)
    return jsonify(cancelado)


@app.get("/api/pedidos/<codigo>")  # READ público pelo código (sem e-mail nem telefone)
def consultar_pedido(codigo):
    pedido = db.um(
        "SELECT codigo, nome, pedido, status, criado_em FROM pedidos WHERE codigo = %s",
        (codigo.strip().upper(),),
    )
    if not pedido:
        return erro("Pedido não encontrado.", 404)
    return jsonify(pedido)


# ---------- ADMINISTRADOR ----------
@app.get("/api/admin/pedidos")  # READ: todos os pedidos de todos os clientes
@auth.exige_admin
def admin_listar_pedidos():
    status = texto(request.args.get("status"))
    if status in STATUS_VALIDOS:
        linhas = db.todos(f"SELECT {COLUNAS_PEDIDO} FROM pedidos WHERE status = %s ORDER BY criado_em DESC", (status,))
    else:
        linhas = db.todos(f"SELECT {COLUNAS_PEDIDO} FROM pedidos ORDER BY criado_em DESC")
    return jsonify(linhas)


@app.put("/api/admin/pedidos/<int:id>")  # UPDATE: status e/ou texto
@auth.exige_admin
def admin_editar_pedido(id):
    d = corpo()
    status, pedido = texto(d.get("status")), texto(d.get("pedido"))
    if status and status not in STATUS_VALIDOS:
        return erro("Status inválido.", 400)
    if len(pedido) > 1000:
        return erro("Pedido grande demais.", 400)
    atualizado = db.um(
        f"""UPDATE pedidos SET status = COALESCE(NULLIF(%s, ''), status), pedido = COALESCE(NULLIF(%s, ''), pedido)
             WHERE id = %s RETURNING {COLUNAS_PEDIDO}""",
        (status, pedido, id),
    )
    if not atualizado:
        return erro("Pedido não encontrado.", 404)
    return jsonify(atualizado)


@app.delete("/api/admin/pedidos/<int:id>")  # DELETE
@auth.exige_admin
def admin_excluir_pedido(id):
    if db.executar("DELETE FROM pedidos WHERE id = %s", (id,)) == 0:
        return erro("Pedido não encontrado.", 404)
    return jsonify(ok=True)


# Controle de usuários
@app.get("/api/admin/usuarios")
@auth.exige_admin
def admin_listar_usuarios():
    return jsonify(
        db.todos(
            """SELECT u.id, u.nome, u.email, u.papel, u.criado_em,
                      (SELECT COUNT(*)::int FROM pedidos p WHERE p.usuario_id = u.id) AS total_pedidos
                 FROM usuarios u ORDER BY u.id"""
        )
    )


@app.put("/api/admin/usuarios/<int:id>")
@auth.exige_admin
def admin_editar_usuario(id):
    d = corpo()
    nome, papel = texto(d.get("nome")), texto(d.get("papel"))
    if papel and papel not in ("cliente", "admin"):
        return erro("Papel inválido.", 400)
    if id == g.usuario["id"] and papel and papel != "admin":
        return erro("Você não pode tirar o seu próprio acesso de administrador.", 400)
    usuario = db.um(
        """UPDATE usuarios SET nome = COALESCE(NULLIF(%s, ''), nome), papel = COALESCE(NULLIF(%s, ''), papel)
            WHERE id = %s RETURNING id, nome, email, papel""",
        (nome, papel, id),
    )
    if not usuario:
        return erro("Usuário não encontrado.", 404)
    return jsonify(usuario)


@app.delete("/api/admin/usuarios/<int:id>")
@auth.exige_admin
def admin_excluir_usuario(id):
    if id == g.usuario["id"]:
        return erro("Você não pode excluir a sua própria conta.", 400)
    if db.executar("DELETE FROM usuarios WHERE id = %s", (id,)) == 0:
        return erro("Usuário não encontrado.", 404)
    return jsonify(ok=True)


# ---------- CHAT COM O KAI (Gemini) ----------
_cliente_gemini = None


def cliente_gemini():
    """Cria o cliente do Gemini só na primeira vez que o chat é usado."""
    global _cliente_gemini
    if _cliente_gemini is None:
        from google import genai

        _cliente_gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _cliente_gemini


def montar_instrucao():
    """Persona + regras + lista de produtos lida do banco (sempre com os preços atuais)."""
    produtos = db.todos("SELECT nome, descricao, preco::float8 AS preco FROM produtos WHERE ativo ORDER BY id")
    linhas = []
    for p in produtos:
        preco = f"{p['preco']:.2f}".replace(".", ",")
        linhas.append(f"- {p['nome']}: {p['descricao']} R$ {preco}.")
    lista = "\n".join(linhas) or "- (nenhum produto disponível no momento)"
    regras = "\n".join(f"{i + 1}. {r}" for i, r in enumerate(REGRAS))
    conhecimento = CONHECIMENTO.replace("{{PRODUTOS}}", lista)
    return f"""
Você é {PERSONA['nome']}, atendente virtual da {PERSONA['empresa']} ({PERSONA['ramo']}).
Seu objetivo: {PERSONA['objetivo']}.
Seu tom: {PERSONA['tom']}

=== CONHECIMENTO DA EMPRESA ===
{conhecimento}

=== REGRAS ===
{regras}

Escreva em texto simples, sem markdown (não use **, # ou tabelas).
"""


def montar_ferramenta(usuario):
    """A IA não salva nada sozinha: ela PEDE para usar esta função e o nosso código grava no banco."""

    def registrar_pedido(nome: str, telefone: str, pedido: str) -> dict:
        """Registra o interesse ou pedido de compra quando o cliente já informou nome, telefone e o que deseja.

        Args:
            nome: Nome do cliente.
            telefone: Telefone ou WhatsApp do cliente.
            pedido: Produto, tamanho e observações do cliente.
        """
        try:
            novo = salvar_pedido(
                nome=texto(nome)[:100],
                telefone=texto(telefone)[:30],
                pedido=texto(pedido)[:1000],
                email=(usuario or {}).get("email", ""),
                usuario_id=(usuario or {}).get("id"),  # se estiver logado, o pedido vai para a conta dele
            )
            return {"sucesso": True, "codigo_do_pedido": novo["codigo"]}
        except Exception as e:  # noqa: BLE001
            print("❌ Erro ao salvar pedido do Kai:", e)
            return {"sucesso": False, "aviso": "Não foi possível registrar o pedido agora."}

    return registrar_pedido


# Histórico por visitante (memória RAM; some se o servidor reiniciar).
historicos = {}


def chamar_gemini(contents, instrucao, ferramenta, tentativas=3):
    from google.genai import errors, types

    for i in range(1, tentativas + 1):
        try:
            return cliente_gemini().models.generate_content(
                model=MODELO,
                contents=contents,
                config=types.GenerateContentConfig(system_instruction=instrucao, tools=[ferramenta]),
            )
        except errors.APIError as e:
            ocupado = e.code in (429, 503)
            if not ocupado or i == tentativas:
                raise
            time.sleep(i * 1.5)  # espera e tenta de novo


@app.post("/api/chat")
def chat():
    d = corpo()
    mensagem = d.get("mensagem")
    session_id = d.get("sessionId") or "anonimo"

    if not isinstance(mensagem, str) or not mensagem.strip():
        return erro("Mensagem vazia.", 400)
    if len(mensagem) > 500:
        return erro("Mensagem muito longa (máximo 500 caracteres).", 400)
    if not os.getenv("GEMINI_API_KEY"):
        return erro("A chave do Gemini não está configurada.", 500)

    historico = historicos.setdefault(session_id, [])
    contents = historico + [{"role": "user", "parts": [{"text": mensagem}]}]

    try:
        resposta = chamar_gemini(contents, montar_instrucao(), montar_ferramenta(g.usuario))
        resposta_texto = (resposta.text or "").strip()
    except Exception as e:  # noqa: BLE001
        print("❌ Erro no chat:", e)
        return erro(str(e) or "Falha ao falar com o Gemini.", 500)

    # Só guarda na memória depois de dar certo.
    historico.append({"role": "user", "parts": [{"text": mensagem}]})
    if resposta_texto:
        historico.append({"role": "model", "parts": [{"text": resposta_texto}]})

    return jsonify(resposta=resposta_texto or "Desculpe, não consegui responder agora. Pode repetir?")


# ---------- ERROS ----------
@app.errorhandler(Exception)
def erro_inesperado(e):
    if isinstance(e, HTTPException):
        if request.path.startswith("/api/"):
            return jsonify(erro=e.description), e.code
        return e
    app.logger.exception(e)
    return erro("Erro interno do servidor.", 500)


# ---------- INICIALIZAÇÃO ----------
# Roda quando o servidor liga (tanto com "python app.py" quanto com gunicorn).
try:
    db.iniciar_banco()
    auth.criar_admin_inicial()
except Exception as e:  # noqa: BLE001
    print("❌ Não consegui preparar o banco de dados:", e)
    print("   Confira a DATABASE_URL no .env.")
    raise

if __name__ == "__main__":
    porta = int(os.getenv("PORT", 3000))
    print(f"✅ {PERSONA['empresa']} no ar: http://localhost:{porta}")
    print(f"🤖 Atendente virtual: {PERSONA['nome']}")
    app.run(host="0.0.0.0", port=porta)
