"""db.py — conexão com o banco Neon (PostgreSQL) e criação das tabelas."""

import os
from contextlib import closing
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    print("⚠️  DATABASE_URL não encontrada! Coloque a string de conexão do Neon no .env.")


def _rodar(sql, params, modo):
    # Abre uma conexão por consulta. É simples e funciona bem com o Neon
    # (que derruba conexões ociosas). A string do Neon já traz sslmode=require.
    with closing(psycopg2.connect(DATABASE_URL, connect_timeout=10)) as conexao:
        with conexao:  # confirma (commit) no fim, ou desfaz (rollback) se der erro
            with conexao.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(sql, params)
                if modo == "todos":
                    return [dict(linha) for linha in cursor.fetchall()]
                if modo == "um":
                    linha = cursor.fetchone()
                    return dict(linha) if linha else None
                return cursor.rowcount


def todos(sql, params=None):
    """SELECT que devolve uma lista de linhas."""
    return _rodar(sql, params, "todos")


def um(sql, params=None):
    """SELECT ou INSERT/UPDATE ... RETURNING que devolve uma linha (ou None)."""
    return _rodar(sql, params, "um")


def executar(sql, params=None):
    """INSERT/UPDATE/DELETE; devolve quantas linhas foram afetadas."""
    return _rodar(sql, params, "linhas")


# Produtos que já existiam no site: entram no banco na primeira vez.
PRODUTOS_INICIAIS = [
    ("Camiseta Oversized", "Algodão pesado, modelagem larga.", 89.90, "img/camiseta.jpg"),
    ("Moletom Capuz", "Felpado por dentro, bolso canguru.", 159.90, "img/moletom.jpg"),
    ("Boné Aba Reta", "Ajuste traseiro, logo bordada.", 59.90, "img/bone.jpg"),
    ("Calça Cargo", "Vários bolsos, caimento solto.", 139.90, "img/calca.jpg"),
    ("Jaqueta Corta-vento", "Leve, ideal para dias de chuva.", 199.90, "img/jaqueta.jpg"),
    ("Bermuda Jeans", "Corte largo, lavagem clara.", 99.90, "img/bermuda.jpg"),
]


def iniciar_banco():
    """Cria as tabelas (schema.sql) e cadastra os produtos iniciais."""
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    executar(sql)

    total = um("SELECT COUNT(*)::int AS total FROM produtos")["total"]
    if total == 0:
        for nome, descricao, preco, imagem in PRODUTOS_INICIAIS:
            executar(
                "INSERT INTO produtos (nome, descricao, preco, imagem) VALUES (%s, %s, %s, %s)",
                (nome, descricao, preco, imagem),
            )
        print("🛍️  Produtos iniciais cadastrados.")
