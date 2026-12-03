"""migrar_pedidos.py — passa os pedidos antigos (pedidos.json) para o banco Neon.
Rode UMA vez:  python migrar_pedidos.py
Pode rodar de novo sem duplicar: pedidos com o mesmo código são ignorados."""

import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import db

BRASILIA = timezone(timedelta(hours=-3))


def gerar_codigo():
    letras = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "AV-" + "".join(secrets.choice(letras) for _ in range(6))


def ler_data(texto):
    """'08/11/2026, 15:32:05' (formato antigo) -> datetime"""
    m = re.search(r"(\d{2})/(\d{2})/(\d{4}),?\s+(\d{2}):(\d{2}):(\d{2})", texto or "")
    if not m:
        return datetime.now(BRASILIA)
    d, mes, ano, h, mi, s = map(int, m.groups())
    return datetime(ano, mes, d, h, mi, s, tzinfo=BRASILIA)


arquivo = Path("pedidos.json")
if not arquivo.exists():
    print("Não encontrei o pedidos.json. Nada para migrar.")
    raise SystemExit

db.iniciar_banco()
antigos = json.loads(arquivo.read_text(encoding="utf-8"))
inseridos = 0

for p in antigos:
    if not p.get("nome") or not p.get("pedido"):
        continue
    inseridos += db.executar(
        """INSERT INTO pedidos (codigo, nome, email, telefone, pedido, criado_em)
           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (codigo) DO NOTHING""",
        (p.get("codigo") or gerar_codigo(), p["nome"], p.get("email", ""), p.get("telefone", ""), p["pedido"], ler_data(p.get("data"))),
    )

print(f"✅ {inseridos} pedido(s) migrado(s) de {len(antigos)}.")
