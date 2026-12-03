-- schema.sql — estrutura do banco de dados da Avulso (PostgreSQL / Neon)
-- É executado automaticamente quando o servidor liga (db.js).
-- Pode rodar de novo sem problema: só cria o que ainda não existe.

-- Clientes e administradores ficam na MESMA tabela; a coluna "papel" diz quem é quem.
CREATE TABLE IF NOT EXISTS usuarios (
  id          SERIAL PRIMARY KEY,
  nome        VARCHAR(100) NOT NULL,
  email       VARCHAR(150) NOT NULL UNIQUE,
  senha_hash  TEXT         NOT NULL,
  papel       VARCHAR(10)  NOT NULL DEFAULT 'cliente' CHECK (papel IN ('cliente', 'admin')),
  criado_em   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Catálogo de produtos (o administrador faz o CRUD aqui).
CREATE TABLE IF NOT EXISTS produtos (
  id         SERIAL PRIMARY KEY,
  nome       VARCHAR(100)  NOT NULL,
  descricao  TEXT          NOT NULL DEFAULT '',
  preco      NUMERIC(10,2) NOT NULL CHECK (preco >= 0),
  imagem     VARCHAR(255)  NOT NULL DEFAULT '',
  ativo      BOOLEAN       NOT NULL DEFAULT TRUE,
  criado_em  TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- Todos os pedidos feitos na loja (formulário, chat com o Kai ou conta do cliente).
-- usuario_id é opcional: dá para pedir sem ter conta.
CREATE TABLE IF NOT EXISTS pedidos (
  id          SERIAL PRIMARY KEY,
  codigo      VARCHAR(12)  NOT NULL UNIQUE,
  usuario_id  INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
  produto_id  INTEGER REFERENCES produtos(id) ON DELETE SET NULL,
  nome        VARCHAR(100) NOT NULL,
  email       VARCHAR(150) NOT NULL DEFAULT '',
  telefone    VARCHAR(30)  NOT NULL DEFAULT '',
  pedido      TEXT         NOT NULL,
  status      VARCHAR(15)  NOT NULL DEFAULT 'novo'
              CHECK (status IN ('novo', 'em_preparo', 'enviado', 'entregue', 'cancelado')),
  criado_em   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pedidos_usuario ON pedidos(usuario_id);
CREATE INDEX IF NOT EXISTS idx_pedidos_status  ON pedidos(status);

-- Logins ativos. Guardamos só o hash do token que está no cookie do navegador.
CREATE TABLE IF NOT EXISTS sessoes (
  token_hash  CHAR(64) PRIMARY KEY,
  usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  expira_em   TIMESTAMPTZ NOT NULL
);
