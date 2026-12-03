# Avulso

Loja fictícia de roupas urbanas (streetwear) com **CRUD completo**, banco de dados **Neon (PostgreSQL)**, contas de cliente e administrador e um atendente virtual com IA chamado **Kai**. Projeto Final da disciplina de Banco de Dados (2º período, Tecnólogo em IA, Piauí Instituto de Tecnologia).

- **GitHub:** https://github.com/AlessandroSales0409/Avulso
- **Site no Render:** _(https://avulso.onrender.com)_

## Integrantes

- Alessandro Sales de Morais Lopes (GitHub: AlessandroSales0409)
- João Gabriel de Oliveira Silva Gramos (GitHub: joaogabo2026)

## Tecnologias

| Camada | Tecnologia |
| --- | --- |
| Front-end | HTML, CSS e JavaScript puro |
| API / servidor | **Python + Flask** (rodando com Gunicorn no Render) |
| Banco de dados | **Neon** (PostgreSQL na nuvem), acessado pela biblioteca `psycopg2` |
| IA | API do Google Gemini (pacote `google-genai`) |
| Deploy | Render |
| Versionamento | Git e GitHub |

## Banco de dados

Usamos **um único banco no Neon**, com 4 tabelas. Cliente e administrador ficam na mesma tabela (`usuarios`); o que muda é a coluna `papel`, que define o que cada um pode ver e fazer.

```mermaid
erDiagram
    usuarios ||--o{ pedidos : "faz"
    produtos ||--o{ pedidos : "é pedido em"
    usuarios ||--o{ sessoes : "tem"

    usuarios {
        int id PK
        varchar nome
        varchar email UK
        text senha_hash
        varchar papel "cliente ou admin"
        timestamptz criado_em
    }
    produtos {
        int id PK
        varchar nome
        text descricao
        numeric preco
        varchar imagem
        boolean ativo
    }
    pedidos {
        int id PK
        varchar codigo UK
        int usuario_id FK
        int produto_id FK
        varchar nome
        varchar email
        varchar telefone
        text pedido
        varchar status
        timestamptz criado_em
    }
    sessoes {
        char token_hash PK
        int usuario_id FK
        timestamptz expira_em
    }
```

| Tabela | Para que serve |
| --- | --- |
| `usuarios` | Contas de clientes e administradores. A senha é guardada como hash (scrypt com sal), nunca em texto puro. |
| `produtos` | Catálogo da loja. O administrador cria, edita e exclui; o site lista só os produtos `ativo = true`. |
| `pedidos` | Todos os pedidos (formulário, chat com o Kai ou conta do cliente). `usuario_id` é opcional: dá para pedir sem ter conta. |
| `sessoes` | Logins ativos (cookie `HttpOnly`). |

Regras no banco: `email` e `codigo` são únicos; `papel` só aceita `cliente` ou `admin`; `status` só aceita `novo`, `em_preparo`, `enviado`, `entregue` ou `cancelado`; `preco` não pode ser negativo. Se um usuário ou produto é excluído, os pedidos dele continuam salvos (`ON DELETE SET NULL`). O script completo está em [`schema.sql`](schema.sql) e é executado automaticamente quando o servidor liga.

### Quem vê o quê

| Perfil | O que pode fazer |
| --- | --- |
| Visitante | Ver produtos, fazer pedido, consultar um pedido pelo código, conversar com o Kai. |
| Cliente (logado) | Tudo do visitante + ver o **próprio** histórico de pedidos, editar e cancelar pedidos ainda "novos". |
| Administrador | Ver **todos** os pedidos de todos os clientes, mudar status, editar e excluir; CRUD de produtos; controle de usuários (mudar papel, excluir). |

## CRUD completo

| Recurso | Create | Read | Update | Delete |
| --- | --- | --- | --- | --- |
| Pedidos | Formulário, chat do Kai ou conta | Meus pedidos / painel admin / consulta por código | Cliente edita o texto; admin muda status e texto | Cliente cancela; admin exclui |
| Produtos | Admin | Site (público) e painel | Admin | Admin |
| Usuários | Cadastro no site | Painel admin | Admin muda papel | Admin exclui |

## Como instalar e rodar

**Precisa de:** Python 3.10 ou mais novo e uma conta gratuita no [Neon](https://neon.tech).

1. Baixe o projeto e instale as bibliotecas (de preferência num ambiente virtual):
```
git clone https://github.com/AlessandroSales0409/Avulso.git
cd Avulso
python -m venv venv
venv\Scripts\activate        (Windows)   |   source venv/bin/activate   (Linux/Mac)
pip install -r requirements.txt
```
2. No Neon, crie um projeto, clique em **Connect** e copie a string de conexão (começa com `postgresql://` e termina com `?sslmode=require`).
3. Crie o `.env` copiando o modelo e preencha:
```
copy .env.exemplo .env
```
```
GEMINI_API_KEY=sua_chave_do_gemini
DATABASE_URL=postgresql://usuario:senha@ep-xxxx.neon.tech/neondb?sslmode=require
ADMIN_EMAIL=admin@avulso.com.br
ADMIN_SENHA=uma-senha-forte
```
4. (Opcional) Se você tem o `pedidos.json` antigo, passe os pedidos para o banco:
```
python migrar_pedidos.py
```
5. Ligue o servidor:
```
python app.py
```
6. Abra **http://localhost:3000**. Na primeira vez o servidor cria as tabelas, cadastra os 6 produtos e cria o administrador com o e-mail e a senha do `.env`.

O painel do administrador fica em **/admin.html**.

## Deploy no Render

1. No Render: **New > Web Service** e conecte o repositório do GitHub.
2. Runtime: **Python 3**. Build Command: `pip install -r requirements.txt`. Start Command: `gunicorn app:app`.
3. Em **Environment**, cadastre as 4 variáveis: `GEMINI_API_KEY`, `DATABASE_URL`, `ADMIN_EMAIL` e `ADMIN_SENHA`. (O Render define a `PORT` sozinho.)
4. Faça o deploy e cole o link do site no topo deste README.

## Rotas da API

| Método | Rota | Quem acessa | O que faz |
| --- | --- | --- | --- |
| POST | `/api/auth/cadastro` | Todos | Cria conta de cliente e já faz login |
| POST | `/api/auth/login` | Todos | Entra |
| POST | `/api/auth/logout` | Todos | Sai |
| GET | `/api/auth/eu` | Todos | Quem está logado |
| GET | `/api/produtos` | Todos | Lista produtos ativos |
| POST | `/api/pedidos` | Todos | Cria pedido |
| GET | `/api/pedidos/:codigo` | Todos | Consulta pedido pelo código |
| GET | `/api/meus-pedidos` | Cliente | Pedidos da própria conta |
| PUT | `/api/meus-pedidos/:id` | Cliente | Edita o próprio pedido (se "novo") |
| DELETE | `/api/meus-pedidos/:id` | Cliente | Cancela o próprio pedido (se "novo") |
| GET | `/api/admin/pedidos?status=` | Admin | Todos os pedidos |
| PUT / DELETE | `/api/admin/pedidos/:id` | Admin | Muda status/texto, exclui |
| GET / POST | `/api/admin/produtos` | Admin | Lista todos, cria |
| PUT / DELETE | `/api/admin/produtos/:id` | Admin | Edita, exclui |
| GET | `/api/admin/usuarios` | Admin | Lista usuários |
| PUT / DELETE | `/api/admin/usuarios/:id` | Admin | Muda papel/nome, exclui |
| POST | `/api/chat` | Todos | Conversa com o Kai |

## Integração com Inteligência Artificial

O **Kai** é o consultor de estilo da Avulso. Ele responde dúvidas sobre produtos, preços, trocas e frete e fica dentro do assunto da loja.

1. O site (`chatbot.js`) envia a mensagem ao servidor Flask, em `/api/chat`.
2. O servidor monta a persona (`persona.py`) junto com a **lista de produtos lida do banco**, então o Kai sempre fala os preços atuais, mesmo depois de o administrador editar o catálogo.
3. Quando o cliente informa nome, telefone e o que quer, o Kai usa a ferramenta `registrar_pedido`, que grava o pedido na tabela `pedidos` (vinculado à conta, se o cliente estiver logado) e devolve o código.

A chave do Gemini fica só no servidor. Ferramentas de IA também foram usadas como apoio no desenvolvimento do projeto.

## Segurança

- Senhas guardadas como hash (scrypt + sal).
- Login por cookie `HttpOnly` + `SameSite=Lax` (e `Secure` no Render); só o hash do token fica no banco.
- Consultas SQL parametrizadas (`%s`), o que evita SQL injection.
- Rotas de administrador protegidas no servidor, não só escondidas no front-end.
- `.env` fora do GitHub (`.gitignore`).

## Estrutura de pastas

```
Avulso/
├── public/
│   ├── css/style.css
│   ├── img/                 (fotos dos produtos)
│   ├── js/
│   │   ├── script.js        (produtos, formulário de contato, consulta por código)
│   │   ├── conta.js         (login, cadastro, meus pedidos)
│   │   ├── admin.js         (painel do administrador)
│   │   └── chatbot.js       (chat do Kai)
│   ├── index.html
│   └── admin.html
├── app.py                   (API Flask: todas as rotas e o chat)
├── db.py                    (conexão com o Neon e criação das tabelas)
├── auth.py                  (senhas, sessões e permissões)
├── persona.py               (persona do Kai)
├── schema.sql               (estrutura do banco)
├── migrar_pedidos.py        (passa o pedidos.json antigo para o banco)
├── requirements.txt         (bibliotecas Python)
├── .env.exemplo
└── README.md
```
