"""auth.py — senhas, login por cookie e proteção das rotas (só biblioteca padrão do Python)."""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import g, jsonify, request

import db

NOME_COOKIE = "avulso_sessao"
DIAS_DE_SESSAO = 7


# ---------- Senhas: nunca guardamos a senha, só um hash com "sal" ----------
def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    resultado = hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1, dklen=64)
    return f"{sal.hex()}:{resultado.hex()}"


def conferir_senha(senha: str, guardado: str) -> bool:
    sal_hex, hash_hex = guardado.split(":")
    calculado = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal_hex), n=2**14, r=8, p=1, dklen=64)
    return hmac.compare_digest(calculado, bytes.fromhex(hash_hex))


# ---------- Sessões ----------
def _sha256(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def _cookie_seguro() -> bool:
    return bool(os.getenv("RENDER")) or os.getenv("FLASK_ENV") == "production"  # Render usa HTTPS


def criar_sessao(resposta, usuario_id: int):
    token = secrets.token_hex(32)
    expira = datetime.now(timezone.utc) + timedelta(days=DIAS_DE_SESSAO)
    db.executar(
        "INSERT INTO sessoes (token_hash, usuario_id, expira_em) VALUES (%s, %s, %s)",
        (_sha256(token), usuario_id, expira),
    )
    resposta.set_cookie(
        NOME_COOKIE,
        token,
        max_age=DIAS_DE_SESSAO * 24 * 60 * 60,
        httponly=True,
        samesite="Lax",
        secure=_cookie_seguro(),
        path="/",
    )


def encerrar_sessao(resposta):
    token = request.cookies.get(NOME_COOKIE)
    if token:
        db.executar("DELETE FROM sessoes WHERE token_hash = %s", (_sha256(token),))
    resposta.delete_cookie(NOME_COOKIE, path="/")


def carregar_usuario():
    """Roda antes de TODA requisição: se o cookie for de um login válido, preenche g.usuario."""
    g.usuario = None
    token = request.cookies.get(NOME_COOKIE)
    if token:
        g.usuario = db.um(
            """SELECT u.id, u.nome, u.email, u.papel
                 FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id
                WHERE s.token_hash = %s AND s.expira_em > NOW()""",
            (_sha256(token),),
        )


# ---------- Decoradores de permissão ----------
def exige_login(funcao):
    @wraps(funcao)
    def interna(*args, **kwargs):
        if not g.usuario:
            return jsonify(erro="Faça login para continuar."), 401
        return funcao(*args, **kwargs)

    return interna


def exige_admin(funcao):
    @wraps(funcao)
    def interna(*args, **kwargs):
        if not g.usuario:
            return jsonify(erro="Faça login para continuar."), 401
        if g.usuario["papel"] != "admin":
            return jsonify(erro="Só o administrador pode fazer isso."), 403
        return funcao(*args, **kwargs)

    return interna


# ---------- Administrador inicial (vem do .env) ----------
def criar_admin_inicial():
    email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    senha = os.getenv("ADMIN_SENHA")
    if not email or not senha:
        print("⚠️  ADMIN_EMAIL / ADMIN_SENHA não definidos: nenhum administrador será criado.")
        return
    if db.um("SELECT 1 AS ok FROM usuarios WHERE email = %s", (email,)):
        return
    db.executar(
        "INSERT INTO usuarios (nome, email, senha_hash, papel) VALUES (%s, %s, %s, 'admin')",
        ("Administrador", email, hash_senha(senha)),
    )
    print(f"👤 Administrador criado: {email}")
